"""Plano de manutencao: leitura PyMuPDF/RapidOCR e PNG com tarefas e nomes de pecas."""
import io
import re
from pathlib import Path
from functools import lru_cache
import fitz
import numpy as np
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
DARK, GREEN, TEXT, MUTED, LIGHT, GREY, GOLD = '#173D2A','#188038','#21362D','#63766E','#F3F6F5','#E4EBE8','#F2C230'

def font(size, bold=False):
    return ImageFont.truetype(str(BASE / ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf')), size)

@lru_cache(maxsize=1)
def engine():
    from rapidocr import RapidOCR
    return RapidOCR()

def read_pages(blob):
    doc = fitz.open(stream=blob, filetype='pdf')
    pages = []
    for page in doc:
        text = page.get_text(sort=True)
        if len(text.strip()) < 100:
            pix = page.get_pixmap(matrix=fitz.Matrix(2.5, 2.5), alpha=False)
            image = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
            result = engine()(np.asarray(image))
            if result.txts:
                items = list(zip(result.boxes, result.txts))
                items.sort(key=lambda x: (round(float(min(pt[1] for pt in x[0])) / 12), float(min(pt[0] for pt in x[0]))))
                text = '\n'.join(str(value) for _, value in items)
        pages.append(text)
    return pages

def parse_plan(pages):
    raw = '\n'.join(pages)
    def get(pattern, default='Não identificado'):
        match = re.search(pattern, raw, re.I)
        return match.group(1).strip() if match else default
    def value_near_label(label_pattern, value_pattern, fallback='Não identificado'):
        lines = [re.sub(r'\s+', ' ', x).strip() for x in raw.splitlines() if x.strip()]
        for i, line in enumerate(lines):
            label = re.search(label_pattern, line, re.I)
            if not label:
                continue
            same_line = line[label.end():].strip(' :-')
            if same_line and re.fullmatch(value_pattern, same_line, re.I):
                return same_line
            for following in lines[i+1:i+4]:
                if re.fullmatch(value_pattern, following, re.I):
                    return following
        return fallback

    interval = get(r'(\d[\d.,]*)\s*horas\s+do\s+motor')
    plan_name = value_near_label(
        r'Nome\s+do\s+Plano', r'[^\n]{3,100}'
    )
    if plan_name == 'Não identificado':
        plan_name = get(r'(Factory\s*Plan[^\n]+)')
    motor_hours = value_near_label(
        r'Servi[cç]o\s+Conclu[ií]do', r'\d{1,6}(?:[.,]\d{1,2})?'
    )
    if motor_hours == 'Não identificado':
        motor_hours = value_near_label(
            r'Horas\s+de\s+Opera[cç][aã]o\s+do\s+Motor',
            r'\d{1,6}(?:[.,]\d{1,2})?'
        )
    data = {
        'modelo': get(r'Modelo\s*:\s*([A-Z0-9]+)'),
        'serie': get(r'(1BM[A-Z0-9]{12,})'),
        'intervalo': interval,
        'plano': plan_name,
        'horas': motor_hours,
        'data': get(r'(\d{1,2}\s+dez\s+20\d{2})'),
        'tarefas': [],
        'pecas': [],
    }
    task_start = re.compile(
        r'^(?:Limpe|Limpar|Lubrifique|Lubrificar|Verifique|Verificar|Aperte|'
        r'Troque|Trocar|Drene|Drenar|Substitua|Substituir|Ajuste|Ajustar|'
        r'Inspecione|Inspecionar|Cheque|Checar|Complete|Completar)\b', re.I
    )
    task_seen = set()
    part_seen = set()
    for page in pages:
        lines = [re.sub(r'\s+', ' ', x).strip() for x in page.splitlines() if x.strip()]
        # Uma tarefa nao precisa ter a linha "Tarefa Incompleta" reconhecida.
        # OCR pode perder essa linha, mas o nome continua presente.
        in_parts = False
        for i, line in enumerate(lines):
            if re.search(r'Pe[cç]as\s+e\s+Fluidos', line, re.I):
                in_parts = True
            if in_parts:
                continue
            if not task_start.match(line):
                continue
            title = line
            # Une descricao quebrada em mais de uma linha.
            if i + 1 < len(lines):
                nxt = lines[i+1]
                if (nxt and nxt[0].islower() and not re.search(
                    r'Tarefa|Sistema|Lubrifica|Cabine|Combustível', nxt, re.I)):
                    title += ' ' + nxt
            key = re.sub(r'\W+', '', title).casefold()
            if key not in task_seen:
                task_seen.add(key)
                data['tarefas'].append({'tarefa': title})

        if not re.search(r'Pe[cç]as\s+e\s+Fluidos', page, re.I):
            continue
        section = re.split(r'Pe[cç]as\s+e\s+Fluidos', page, flags=re.I)[-1]
        section = re.split(r'Observa[cç]|Fotos e Documentos|Custo', section, flags=re.I)[0]
        ls = [x.strip() for x in section.splitlines() if x.strip()]
        # Codigo pode estar na mesma linha da descricao (ex.: Filtro ... AT433554)
        # ou isolado na linha seguinte.
        code_pattern = re.compile(r'\b([A-Z]{1,3}\d{5,8})\b', re.I)
        for i, line in enumerate(ls):
            match = code_pattern.search(line)
            if not match:
                continue
            code = match.group(1).upper()
            if code in part_seen:
                continue
            part_seen.add(code)
            desc = line[:match.start()].strip(' -:')
            if not desc:
                desc = next((x for x in reversed(ls[max(0,i-3):i])
                             if len(x)>4 and not re.fullmatch(r'\d+',x)), '')
            if not desc:
                desc = 'Descrição não identificada'
            # Caso "Filtro" apareca na linha anterior, completa o nome.
            if i>0 and ls[i-1].casefold() in ('filtro','óleo','fluido'):
                desc = ls[i-1] + ' ' + desc
            qty = 1
            suffix = line[match.end():].strip()
            q = re.search(r'\b(\d{1,3})\b', suffix)
            if q:
                qty = int(q.group(1))
            elif i+1<len(ls) and re.fullmatch(r'\d{1,3}', ls[i+1]):
                qty = int(ls[i+1])
            data['pecas'].append({'codigo':code,'descricao':desc,'quantidade':qty})
    return data

def make_png(data):
    W = 1600
    probe = ImageDraw.Draw(Image.new('RGB', (1,1)))
    def wrap(value, max_width, size=18):
        output, current = [], ''
        for word in str(value).split():
            candidate = (current+' '+word).strip()
            if probe.textbbox((0,0), candidate, font=font(size))[2] <= max_width:
                current = candidate
            else:
                if current: output.append(current)
                current = word
        if current: output.append(current)
        return output or ['']
    task_lines = [wrap(t['tarefa'], 1300) for t in data['tarefas']]
    part_lines = [wrap(p['descricao'], 1030) for p in data['pecas']]
    task_heights = [max(54, 25*len(lines)+17) for lines in task_lines]
    part_heights = [max(54, 25*len(lines)+17) for lines in part_lines]
    tasks_y = 350
    parts_y = tasks_y + 90 + sum(task_heights) + 20
    H = parts_y + 90 + sum(part_heights) + 148
    image = Image.new('RGBA', (W,H), 'white'); draw = ImageDraw.Draw(image)
    def text(x,y,value,size=18,color=TEXT,bold=False):
        draw.text((x,y),str(value),font=font(size,bold),fill=color)
    def box(x,y,w,h,fill='white'):
        draw.rounded_rectangle((x,y,x+w,y+h),radius=9,fill=fill,outline=GREY,width=2)
    def logo(filename, maxw,maxh,x,y):
        path=BASE/filename
        if not path.is_file():return
        with Image.open(path) as source: im=source.convert('RGBA')
        im.thumbnail((maxw,maxh),Image.Resampling.LANCZOS)
        image.alpha_composite(im,(x+(maxw-im.width)//2,y+(maxh-im.height)//2))
    draw.rectangle((0,0,W,110),fill=DARK);draw.rectangle((0,0,9,110),fill=GOLD)
    # Foto do trator no cabecalho, sem cobrir titulo nem data.
    tractor_path = BASE / 'trator_cabecalho.png'
    if tractor_path.is_file():
        with Image.open(tractor_path) as source:
            tractor = source.convert('RGBA').resize((350,110),Image.Resampling.LANCZOS)
        image.alpha_composite(tractor,(880,0))
        # Transicao gradual da cor verde para a imagem.
        fade = Image.new('RGBA',(350,110))
        px = fade.load()
        for xx in range(350):
            alpha = int(255*max(0,1-xx/100))
            for yy in range(110):
                px[xx,yy]=(23,61,42,alpha)
        image.alpha_composite(fade,(880,0))
    draw.rectangle((1232,0,1600,110),fill=DARK)
    draw.rounded_rectangle((29,7,123,103),radius=9,fill='white')
    logo('imagem - csc.png',85,85,34,12)
    draw.line((145,14,145,99),fill='#93B9A2',width=2)
    text(169,10,'PLANO DE MANUTENÇÃO',31,'white',True)
    text(170,52,f"JOHN DEERE {data['modelo']} | Manutenção {data['intervalo']} h",18,'#F0F7F1')
    draw.rectangle((1232,0,1600,110),fill=DARK)
    draw.polygon([(1555,0),(1600,0),(1600,110),(1510,110)],fill=GOLD)
    text(1250,22,'DATA DA CONCLUSÃO',15,'#D8E8DF',True)
    text(1250,54,data['data'],18,'white')
    cards=[('TAREFAS DO PLANO',len(data['tarefas'])),('PEÇAS DIFERENTES',len(data['pecas'])),
           ('UNIDADES NECESSÁRIAS',sum(p['quantidade'] for p in data['pecas'])),('HORAS DO MOTOR',data['horas'])]
    for i,(label,value) in enumerate(cards):
        x=24+i*396;box(x,129,373,101,LIGHT)
        draw.rectangle((x,137,x+6,223),fill=GREEN if i<2 else GOLD)
        text(x+20,147,label,15,MUTED,True);text(x+20,177,value,29,DARK,True)
    box(24,247,1552,86,LIGHT)
    text(44,263,f"Plano: {data['plano']}",17,DARK,True)
    text(44,296,f"Horas de operação do motor: {data['horas']} h | Intervalo: {data['intervalo']} h",17)
    box(24,tasks_y,1552,80+sum(task_heights))
    text(44,tasks_y+14,'TODAS AS TAREFAS DO PLANO',22,DARK,True)
    draw.rectangle((42,tasks_y+49,1558,tasks_y+79),fill=GREY)
    text(54,tasks_y+54,'Nº',15,DARK,True);text(125,tasks_y+54,'Tarefa completa',15,DARK,True)
    y=tasks_y+81
    for i,(task,lines,height) in enumerate(zip(data['tarefas'],task_lines,task_heights)):
        if i%2==0:draw.rectangle((42,y,1558,y+height-2),fill='#F8FAF9')
        text(54,y+10,f'{i+1:02d}',16,DARK,True)
        for j,line in enumerate(lines):text(125,y+8+j*25,line,18)
        y+=height
    box(24,parts_y,1552,80+sum(part_heights))
    text(44,parts_y+14,'QUADRO DE PEÇAS E FLUIDOS NECESSÁRIOS',22,DARK,True)
    draw.rectangle((42,parts_y+49,1558,parts_y+79),fill=GREY)
    for x,label in [(53,'Código'),(330,'Nome / descrição completa'),(1450,'Qtd.')]:text(x,parts_y+54,label,15,DARK,True)
    y=parts_y+81
    for i,(part,lines,height) in enumerate(zip(data['pecas'],part_lines,part_heights)):
        if i%2==0:draw.rectangle((42,y,1558,y+height-2),fill='#F8FAF9')
        text(53,y+10,part['codigo'],17,DARK,True)
        for j,line in enumerate(lines):text(330,y+8+j*25,line,18)
        text(1450,y+10,part['quantidade'],18,DARK,True)
        y+=height
    text(28,H-126,'Fonte: PDF do plano de manutenção. Confira as informações reconhecidas antes do envio.',13,MUTED)
    draw.line((25,H-113,W-25,H-113),fill=GREY,width=2)
    logo('Marca-Horizontal---Alvorada 1.png',750,84,(W-750)//2,H-99)
    out=io.BytesIO();image.convert('RGB').save(out,format='PNG');return out.getvalue()

def main():
    st.subheader('Plano de manutenção')
    uploaded=st.file_uploader('PDF do plano de manutenção',type=['pdf'],key='maintenance_pdf')
    if uploaded is None:return
    try:data=parse_plan(read_pages(uploaded.getvalue()))
    except Exception as error:st.error(f'Falha ao interpretar o plano: {error}');return
    # Relatorio gerado diretamente apos o upload, sem formulario de conferencia.
    st.write(
        f"**Identificados:** {len(data['tarefas'])} tarefas e "
        f"{len(data['pecas'])} peças."
    )
    if not data['tarefas']:
        st.warning('Nenhuma tarefa foi reconhecida automaticamente neste PDF.')
    if not data['pecas']:
        st.warning('Nenhuma peça foi reconhecida automaticamente neste PDF.')

    try:
        png = make_png(data)
    except (OSError, ValueError) as error:
        st.error(f'Falha ao gerar imagem: {error}')
        return

    st.image(png, caption='Plano de manutenção em uma única imagem', use_container_width=True)
    safe = re.sub(r'[^A-Za-z0-9]', '_', data['modelo'])
    st.download_button(
        'Baixar plano PNG',
        png,
        file_name=f'Plano_Manutencao_{safe}.png',
        mime='image/png',
        key='m_download',
    )
