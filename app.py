"""Monitoramento Service Center - imagem unica PNG.
Dependencias: streamlit, PyMuPDF, Pillow.
"""
import io
import re
from pathlib import Path
import fitz
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

GREEN='#147A36'; DARK='#173D2A'; LIGHT='#F3F6F5'; GREY='#E5ECEB'; TEXT='#21322C'; MUTED='#667872'; GOLD='#F1C430'
FONTS=[('C:/Windows/Fonts/arial.ttf','C:/Windows/Fonts/arialbd.ttf'),('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')]
def f(sz,b=False):
    for a,z in FONTS:
        if Path(z if b else a).is_file():return ImageFont.truetype(z if b else a,sz)
    try:return ImageFont.truetype('DejaVuSans-Bold.ttf' if b else 'DejaVuSans.ttf',sz)
    except OSError:return ImageFont.load_default(size=sz)

def read_pdf(blob):
    pdf=fitz.open(stream=blob,filetype='pdf')
    pages=[p.get_text(sort=True) for p in pdf]
    raw='\n'.join(pages)
    date=re.search(r'\d{2}/\d{2}/\d{4},\s*\d{2}:\d{2}',raw)
    chassis=re.search(r'\b1[A-Z0-9]{16}\b',raw)
    model=re.search(r'\b(20\d{2})\s+JOHN DEERE\s+([^\n]+)',raw)
    # A captura e feita antes de retirar cabecalhos; o nome pode estar acima de endereco diferente.
    customer=re.search(r'(?m)^\s*([A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][A-ZÁÀÂÃÉÊÍÓÔÕÚÇ ]{5,})\s*\n\s*[^\n]+\n\s*[^\n]*\bRS\b',raw)
    guarantee=re.search(r'Informações de garantia\s+(\d+)\s+Expirado',raw)
    tickets=re.search(r'Tíquetes\s+(\d+)\s+Em andamento',raw)
    status={}
    for label,key in [('Aberto','Aberto'),('Em andamento','Em andamento'),('Adiado e Dispensado','Adiado / dispensado'),('Concluído','Concluído')]:
        match=re.search(re.escape(label)+r'\s*\((\d+)\)',raw)
        status[key]=int(match.group(1)) if match else None
    totals=re.search(r'Alertas\s+(\d+)\s+DTCs?\s+(\d+)\s+Expert Alerts?',raw)
    # Limpeza de elementos de pagina sem apagar conteudo entre duas paginas.
    clean=[]
    for page in pages:
        page=re.sub(r'(?m)^\s*\d{2}/\d{2}/\d{4},\s*\d{2}:\d{2}\s+1[A-Z0-9]{16}\s*$','',page)
        page=re.sub(r'(?m)^\s*https?://servicecenter\.deere\.com/equipment/[^\n]+','',page)
        page=re.sub(r'(?m)^\s*Copyright ©[^\n]*','',page)
        clean.append(page)
    body='\n'.join(clean)
    body=body.split('Alertas',1)[-1]
    body=re.split(r'PMPs\s*-\s*Programas',body)[0]
    # Identifica os cabeçalhos de cada cartão, inclusive códigos com vírgula.
    # [ \t] evita que a regex consuma linhas de outras páginas.
    code=r'(?m)^[ \t]*([A-Z]{2,4}\d?[ \t]+\d{6}[.,]\d{2})[ \t]+(Informação|Serviço|Crítico|Atenção)[ \t]*$'
    expert=r'(?m)^\s*(O Monitor 4600 Apresenta Baixo Desempenho em Algumas)\s*\n\s*(Condições)\s*\n\s*(Informação|Serviço)\s*$'
    found=[]
    for m in re.finditer(code,body):
        found.append((m.start(),m.end(),m.group(1).replace(',','.').strip(),m.group(2),'DTC'))
    for m in re.finditer(expert,body):
        found.append((m.start(),m.end(),m.group(1)+' '+m.group(2),m.group(3),'Expert Alert'))
    found.sort()
    alerts=[]
    for i,(start,end,code_value,sev,kind) in enumerate(found):
        block=body[end:found[i+1][0] if i+1<len(found) else len(body)]
        if kind=='DTC':
            desc=re.sub(r'\s+',' ',block.split('Total de ocorrências')[0]).strip()
            desc=re.sub(r'^'+re.escape(code_value).replace('\\.', '[.,]')+r'\s*','',desc)
            # Captura números mesmo quando o código do cabeçalho usa vírgula.
            m=re.search(r'Total de ocorrências\s+Última ocorrência\s*(\d+)\s+(\d{1,2} de [^\n|]+?BRT)\s*\|\s*(\d+[.,]\d+)',block)
        else:
            desc=code_value
            m=re.search(r'Categoria\s+Total de ocorrências\s+Expert Alert\s*[–-]\s*Tempo de operação\s+(\d+)\s+Última ocorrência\s+Solução\s+(\d{1,2} de [^\n|]+?BRT)\s*\|\s*(\d+[.,]\d+)',block)
        alerts.append({'codigo':code_value,'tipo':kind,'severidade':sev,'descricao':desc,
                       'ocorrencias':int(m.group(1)) if m else None,
                       'ultima':m.group(2).strip() if m else 'Não identificada',
                       'horimetro':float(m.group(3).replace(',','.')) if m else None})
    return {'chassi':chassis.group() if chassis else 'Não identificado','modelo':model.group(2) if model else 'Não identificado',
            'ano':model.group(1) if model else '', 'cliente':customer.group(1).strip() if customer else 'Não identificado',
            'registro':date.group() if date else 'Não identificado', 'status':status,
            'tickets':int(tickets.group(1)) if tickets else None,
            'garantias':int(guarantee.group(1)) if guarantee else None,
            'dtc_declarados':int(totals.group(1)) if totals else None,
            'expert_declarados':int(totals.group(2)) if totals else None,
            'alertas':alerts,'paginas':len(pdf)}

def split_guidance(description):
    """Nome completo antes do primeiro ' - '; orientacoes literalmente depois."""
    value=re.sub(r'\s+',' ',description or '').strip()
    if ' - ' not in value:
        return value, []
    name, guidance=value.split(' - ',1)
    return name.strip(), [guidance.strip()] if guidance.strip() else []

def hr(v):return f'{v:,.2f}'.replace(',','X').replace('.',',').replace('X','.')+' h' if v is not None else 'N/D'

def make_png(data,alerts,actions):
    W=1600; n=len(alerts); chart_h=max(275,96+n*40); row_h=112; table_h=90+max(1,n)*row_h; y0=247+chart_h+17; action_y=y0+table_h+16; H=action_y+max(145,70+len(actions)*53+35)
    img=Image.new('RGB',(W,H),'#FFFFFF');d=ImageDraw.Draw(img)
    def txt(x,y,s,size=18,col=TEXT,b=False,maxw=None):
        s=str(s);font=f(size,b)
        if maxw:
            while s and d.textbbox((0,0),s,font=font)[2]>maxw-18:s=s[:-1]
            if s!=str(s):s=s.rstrip()+'...'
        d.text((x,y),s,font=font,fill=col)
    def box(x,y,w,h,fill='#FFFFFF',outline=GREY,r=9):d.rounded_rectangle((x,y,x+w,y+h),radius=r,fill=fill,outline=outline,width=2)
    # Faixa superior, sem uso de logo oficial nao fornecido.
    d.rectangle((0,0,W,110),fill=DARK)
    d.rectangle((0,0,9,110),fill=GOLD)
    txt(35,17,'MONITORAMENTO DE ALERTAS',35,'#FFFFFF',True)
    txt(37,62,f"JOHN DEERE {data['modelo']}  |  Ano {data['ano']}",19,'#D8E8DF',maxw=1070)
    txt(37,87,f"Cliente: {data['cliente']}  |  Chassi: {data['chassi']}",16,'#D8E8DF',maxw=1120)
    txt(1240,27,'REGISTRO DO RELATÓRIO',15,'#D8E8DF',True)
    txt(1240,55,data['registro'],18,'#FFFFFF')
    d.polygon([(1555,0),(1600,0),(1600,110),(1510,110)],fill=GOLD)
    latest=max((a['horimetro'] for a in alerts if a['horimetro'] is not None),default=None)
    total=sum(a['ocorrencias'] or 0 for a in alerts)
    kpis=[('DTCs NO DOCUMENTO',data['dtc_declarados'] if data['dtc_declarados'] is not None else sum(a['tipo']=='DTC' for a in alerts)),
          ('OCORRÊNCIAS REGISTRADAS',total),('TÍQUETES EM ANDAMENTO',data['tickets'] if data['tickets'] is not None else 'N/D'),
          ('ÚLTIMO HORÍMETRO REGISTRADO',hr(latest))]
    for i,(label,val) in enumerate(kpis):
        x=24+i*396;box(x,129,373,101,fill='#F5F8F6')
        d.rectangle((x,137,x+6,223),fill=GREEN if i<2 else GOLD)
        txt(x+20,147,label,15,MUTED,True,maxw=335)
        txt(x+20,177,val,30,DARK,True,maxw=330)
    # Graficos e status: altura acompanha numero de registros.
    # chart_h calculado antes da criacao da imagem
    box(24,247,960,chart_h);box(1000,247,576,chart_h)
    txt(45,265,'OCORRÊNCIAS POR CÓDIGO',21,DARK,True)
    maxcount=max([a['ocorrencias'] or 0 for a in alerts] or [1]) or 1
    for i,a in enumerate(alerts):
        y=305+i*40
        txt(45,y,a['codigo'],15,TEXT,maxw=245)
        d.rounded_rectangle((305,y+4,891,y+24),radius=4,fill='#E8EEEB')
        width=round(586*(a['ocorrencias'] or 0)/maxcount)
        if width:d.rounded_rectangle((305,y+4,305+width,y+24),radius=4,fill=GREEN)
        txt(906,y,a['ocorrencias'] if a['ocorrencias'] is not None else 'N/D',17,DARK,True)
    txt(1021,265,'STATUS DOS ALERTAS',21,DARK,True)
    for i,(label,val) in enumerate(data['status'].items()):
        y=307+i*47
        box(1022,y,532,39,fill=LIGHT,r=4)
        txt(1040,y+9,label,17)
        txt(1504,y+8,val if val is not None else 'N/D',19,DARK,True)
    txt(1022,247+chart_h-30,'Severidade transcrita do Service Center',15,MUTED,maxw=530)
    # Tabela com todos os alertas, sem limitar a 2 ou 4.
    y0=247+chart_h+17
    box(24,y0,1552,table_h)
    txt(44,y0+15,'DETALHAMENTO DE TODOS OS ALERTAS',21,DARK,True)
    d.rectangle((42,y0+53,1558,y0+88),fill=GREY)
    cols=[(53,'Código'),(343,'Descrição'),(1065,'Ocorrências'),(1205,'Última ocorrência'),(1432,'Horímetro')]
    for x,label in cols:txt(x,y0+62,label,15,DARK,True)
    for i,a in enumerate(alerts):
        y=y0+92+i*row_h
        if i%2==0:d.rectangle((42,y-2,1558,y+row_h-3),fill='#F8FAF9')
        # Para Expert Alerts, o titulo completo e exibido na descricao.
        code_label='Expert Alert' if a['tipo']=='Expert Alert' else a['codigo']
        txt(53,y+9,code_label,15,TEXT,True,maxw=280)
        name,_=split_guidance(a['descricao'])
        # Quebra o nome do alerta em linhas sem cortar o texto.
        words=name.split(); current=''; lines=[]
        for word in words:
            test=(current+' '+word).strip()
            if d.textbbox((0,0),test,font=f(14))[2] <= 690:current=test
            else:
                if current:lines.append(current)
                current=word
        if current:lines.append(current)
        for j,line in enumerate(lines[:5]):txt(343,y+7+j*19,line,14,TEXT)
        txt(1077,y+9,a['ocorrencias'] if a['ocorrencias'] is not None else 'N/D',16,DARK,True)
        txt(1205,y+9,a['ultima'],12,TEXT,maxw=214)
        txt(1432,y+9,hr(a['horimetro']),13,TEXT,maxw=123)
    # Acoes somente quando o usuario as fornece, nunca inventadas.
    action_y=y0+table_h+16
    box(24,action_y,1552,max(100,70+len(actions)*53),fill=LIGHT)
    txt(44,action_y+12,'ORIENTAÇÕES PRESENTES NOS ALERTAS',21,DARK,True)
    if actions:
        for i,(code,guide) in enumerate(actions):
            yy=action_y+49+i*53
            d.rectangle((43,yy-3,49,yy+36),fill=GREEN)
            txt(63,yy,code,16,DARK,True,maxw=240)
            txt(320,yy,guide,16,TEXT,maxw=1220)
    else:
        txt(45,action_y+52,'Nenhuma orientação explícita identificada nos alertas. Solicite avaliação técnica.',17,TEXT,maxw=1495)
    txt(27,H-28,'Fonte: PDF Service Center. Conferir os dados antes de compartilhar. DTCs e Expert Alerts são apresentados separadamente.',13,MUTED)
    out=io.BytesIO();img.save(out,format='PNG');return out.getvalue()

def main():
    st.set_page_config(page_title='Monitoramento de alertas',layout='wide')
    st.title('Monitoramento de alertas | Relatório em uma imagem')
    upload=st.file_uploader('Importar PDF do Service Center',type=['pdf'])
    if not upload:return
    try:data=read_pdf(upload.getvalue())
    except Exception as e:st.error(f'Falha na leitura do PDF: {e}');return
    st.caption(f"PDF com {data['paginas']} páginas. Os alertas são reunidos mesmo quando as ocorrências estão na página seguinte.")
    c1,c2,c3=st.columns(3)
    data['cliente']=c1.text_input('Cliente',data['cliente'])
    data['modelo']=c2.text_input('Modelo',data['modelo'])
    data['chassi']=c3.text_input('Chassi',data['chassi'])
    alerts=[]
    for i,a in enumerate(data['alertas']):
        a=a.copy()
        with st.expander(f"{a['codigo']} | {a['tipo']} | {a['ocorrencias']} ocorrências"):
            a['descricao']=st.text_area('Descrição',a['descricao'],key=f'd{i}')
            c1,c2,c3=st.columns(3)
            a['ocorrencias']=c1.number_input('Ocorrências',min_value=0,value=a['ocorrencias'] or 0,key=f'n{i}')
            a['ultima']=c2.text_input('Última ocorrência',a['ultima'],key=f'u{i}')
            a['horimetro']=c3.number_input('Horímetro',min_value=0.0,value=float(a['horimetro'] or 0),key=f'h{i}')
        alerts.append(a)
    dtcs=sum(a['tipo']=='DTC' for a in alerts);experts=sum(a['tipo']=='Expert Alert' for a in alerts)
    st.write(f'**Extraídos:** {dtcs} DTCs e {experts} Expert Alerts; {sum(a["ocorrencias"] or 0 for a in alerts)} ocorrências.')
    expected=(data['dtc_declarados'],data['expert_declarados'])
    if expected[0] is not None and (dtcs,experts)!=expected:
        st.error(f'Atenção: o cabeçalho do PDF indica {expected[0]} DTCs e {expected[1]} Expert Alerts, mas foram extraídos {dtcs} e {experts}. Revise antes de enviar.')
    if any(a['ultima']=='Não identificada' for a in alerts):st.warning('Há alertas com data ou quantidade não reconhecida. Confira o PDF original.')
    st.subheader('Orientações extraídas do próprio PDF')
    guidance=[]
    for i,a in enumerate(alerts):
        _,suggestions=split_guidance(a['descricao'])
        if suggestions:
            for j,suggestion in enumerate(suggestions):
                revised=st.text_input(f"{a['codigo']} | Orientação {j+1}",suggestion,key=f'action_{i}_{j}')
                if revised.strip():guidance.append((a['codigo'],revised.strip()))
        else:
            st.caption(f"{a['codigo']}: nenhuma orientação explícita reconhecida.")
    png=make_png(data,alerts,guidance)
    st.image(png,caption='Prévia do relatório em uma única imagem',use_container_width=True)
    st.download_button('Baixar imagem PNG',png,file_name=f"Monitoramento_{re.sub('[^A-Za-z0-9]','_',data['chassi'])}.png",mime='image/png',type='primary')
if __name__=='__main__':main()
