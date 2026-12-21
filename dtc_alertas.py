"""Relatório DTCs: PDF -> resumo extraído -> imagem PNG.
Mantém a extração, os indicadores, as orientações e o layout do relatório.
"""
import io
import re
from pathlib import Path

import fitz
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
DARK = '#173D2A'
GREEN = '#188038'
GREY = '#E4EBE8'
TEXT = '#21362D'
MUTED = '#63766E'
LIGHT = '#F3F6F5'
GOLD = '#F2C230'
SEVERITY = {
    'informação': '#1785C1', 'serviço': '#E6A900', 'parada': '#D83A3A',
    'crítico': '#D83A3A', 'alto': '#D83A3A', 'atenção': '#E6A900',
    'médio': '#E6A900', 'medio': '#E6A900', 'baixo': '#1785C1',
    'não identificada': '#71818A', 'nao identificada': '#71818A',
}
OPTIONS = ['Informação', 'Serviço', 'Parada', 'Crítico', 'Alto',
           'Atenção', 'Médio', 'Baixo', 'Não identificada']


def font(size, bold=False):
    name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    return ImageFont.truetype(str(BASE_DIR / name), size)


def color_for(severity):
    return SEVERITY.get(str(severity).casefold().strip(), '#71818A')


def split_guidance(value, is_expert=False):
    value = re.sub(r'\s+', ' ', value or '').strip()
    if is_expert or ' - ' not in value:
        return value, []
    title, action = value.split(' - ', 1)
    return title, [action.strip()] if action.strip() else []


def extract_customer(raw):
    lines = [line.strip() for line in raw.splitlines()]
    start = next((i for i, line in enumerate(lines) if 'Visão geral' in line), 0)
    end = next((i for i in range(start + 1, len(lines))
                if 'Histórico de conversação' in lines[i]), len(lines))
    section = lines[start:end]
    ignored = ('VISÃO GERAL', 'MANUTENÇÃO', 'MONITOR', 'DIAGNOSTICAR',
               'JOHN DEERE', 'SERVICE CENTER', 'ESTRADA', 'RUA', 'AVENIDA',
               'RODOVIA', 'BR ', 'RS ', 'ALERTAS')
    for i, line in enumerate(section):
        if (len(line.split()) < 2 or line != line.upper()
                or not re.fullmatch(r'[A-ZÁÀÂÃÉÊÍÓÔÕÚÇÜ\s]+', line)):
            continue
        if any(term in line for term in ignored):
            continue
        nearby = ' '.join(section[i + 1:i + 5]).upper()
        if any(term in nearby for term in ('ESTRADA', 'RUA', 'AVENIDA',
                                           'RODOVIA', '@', 'RS ', 'BR ', 'CEP')):
            return line
    return 'Não identificado'


def read_pdf(blob):
    doc = fitz.open(stream=blob, filetype='pdf')
    pages = [page.get_text(sort=True) for page in doc]
    raw = '\n'.join(pages)
    date = re.search(r'\d{2}/\d{2}/\d{4},\s*\d{2}:\d{2}', raw)
    chassis = re.search(r'\b1[A-Z0-9]{16}\b', raw)
    model = re.search(r'\b(20\d{2})\s+JOHN DEERE\s+([^\n]+)', raw)
    status = {}
    for label, key in [
        ('Aberto', 'Aberto'), ('Em andamento', 'Em andamento'),
        ('Adiado e Dispensado', 'Adiado / dispensado'),
        ('Concluído', 'Concluído'),
    ]:
        match = re.search(re.escape(label) + r'\s*\((\d+)\)', raw)
        status[key] = int(match.group(1)) if match else None
    totals = re.search(
        r'Alertas\s+(?:Em andamento\s+)?(\d+)\s+DTCs?\s+'
        r'(\d+)\s+Expert Alerts?', raw, re.I
    )
    fallback = re.search(r'Alertas\s+Em andamento\s+(\d+)\s+DTCs?', raw, re.I)
    ticket = re.search(r'Tíquetes\s+(\d+)\s+Em andamento', raw)
    cleaned = []
    for page in pages:
        page = re.sub(
            r'(?m)^\s*\d{2}/\d{2}/\d{4},\s*\d{2}:\d{2}\s+'
            r'1[A-Z0-9]{16}\s*$', '', page
        )
        page = re.sub(
            r'(?m)^\s*https?://servicecenter\.deere\.com/equipment/[^\n]+',
            '', page
        )
        page = re.sub(r'(?m)^\s*Copyright ©[^\n]*', '', page)
        cleaned.append(page)
    body = '\n'.join(cleaned)
    if 'Alertas' in body:
        body = re.split(
            r'PMPs\s*-\s*Programas', body.split('Alertas', 1)[1]
        )[0]
    labels = r'Informação|Serviço|Parada|Crítico|Alto|Atenção|Médio|Medio|Baixo'
    dtc = re.compile(
        rf'(?m)^[ \t]*(?P<code>[A-Z]{{2,4}}\d?[ \t]+\d{{6}}[.,]\d{{2}})'
        rf'[ \t]+(?P<sev>{labels})[ \t]*$', re.I
    )
    expert = re.compile(
        rf'(?P<name>[^\n]{{5,}}?)\s+(?P<sev>{labels})\s+Categoria\s+'
        rf'(?:Total de ocorrências\s+)?Expert Alert\s*[–-]\s+'
        rf'(?P<category>.*?)\s+(?P<count>\d+)\s+Última ocorrência\s+'
        rf'(?:Solução\s+)?(?P<last>\d{{1,2}} de .*?BRT)\s*\|\s*'
        rf'(?P<hour>\d+[.,]\d+)', re.I | re.S
    )
    matches = []
    for match in dtc.finditer(body):
        matches.append({
            'start': match.start(), 'end': match.end(),
            'code': match.group('code').replace(',', '.'),
            'severity': match.group('sev'), 'type': 'DTC',
        })
    for match in expert.finditer(body):
        matches.append({
            'start': match.start(), 'end': match.end(),
            'code': match.group('name').strip(),
            'severity': match.group('sev'), 'type': 'Expert Alert',
            'count': int(match.group('count')),
            'last': match.group('last').strip(),
            'hour': float(match.group('hour').replace(',', '.')),
        })
    matches.sort(key=lambda item: item['start'])
    alerts = []
    for i, item in enumerate(matches):
        if item['type'] == 'Expert Alert':
            alerts.append({
                'codigo': item['code'], 'tipo': 'Expert Alert',
                'severidade': item['severity'], 'descricao': item['code'],
                'ocorrencias': item['count'], 'ultima': item['last'],
                'horimetro': item['hour'],
            })
            continue
        block = body[
            item['end']:matches[i + 1]['start'] if i + 1 < len(matches) else len(body)
        ]
        desc = re.sub(r'\s+', ' ', block.split('Total de ocorrências', 1)[0]).strip()
        desc = re.sub(r'^[A-Z]{2,4}\d?\s+\d{6}[.,]\d{2}\s*', '', desc)
        match = re.search(
            r'Total de ocorrências\s+Última ocorrência\s*(\d+)\s+'
            r'(\d{1,2} de [^\n|]+?BRT)\s*\|\s*(\d+[.,]\d+)', block
        )
        alerts.append({
            'codigo': item['code'], 'tipo': 'DTC',
            'severidade': item['severity'], 'descricao': desc,
            'ocorrencias': int(match.group(1)) if match else None,
            'ultima': match.group(2).strip() if match else 'Não identificada',
            'horimetro': float(match.group(3).replace(',', '.')) if match else None,
        })
    return {
        'cliente': extract_customer(raw),
        'chassi': chassis.group() if chassis else 'Não identificado',
        'modelo': model.group(2).strip() if model else 'Não identificado',
        'ano': model.group(1) if model else '',
        'registro': date.group() if date else 'Não identificado',
        'status': status,
        'tickets': int(ticket.group(1)) if ticket else None,
        'dtc_declarados': int(totals.group(1)) if totals else
                         int(fallback.group(1)) if fallback else None,
        'expert_declarados': int(totals.group(2)) if totals else None,
        'alertas': alerts,
    }


def hours(value):
    if value is None:
        return 'N/D'
    return f'{value:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.') + ' h'


def paste_logo(image, filename, w, h, x, y):
    with Image.open(BASE_DIR / filename) as source:
        logo = source.convert('RGBA')
    logo.thumbnail((w, h), Image.Resampling.LANCZOS)
    image.alpha_composite(
        logo, (x + (w - logo.width) // 2, y + (h - logo.height) // 2)
    )


def make_png(data, alerts, actions):
    width = 1600
    probe = ImageDraw.Draw(Image.new('RGB', (1, 1)))

    def wrap(value, max_width, size=16, bold=False):
        lines, current = [], ''
        selected_font = font(size, bold)
        for word in str(value).split():
            trial = (current + ' ' + word).strip()
            if probe.textbbox((0, 0), trial, font=selected_font)[2] <= max_width:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines or ['']

    chart_height = max(340, 105 + len(alerts) * 44)
    rows = [wrap(split_guidance(a['descricao'], a['tipo'] == 'Expert Alert')[0],
                 665, 15) for a in alerts]
    heights = [max(57, len(lines) * 23 + 17) for lines in rows]
    table_height = 90 + sum(heights) if alerts else 147
    action_lines = [(code, wrap(guide, 1160, 16)) for code, guide in actions]
    action_heights = [
        max(51, len(lines) * 24 + 20,
            len(wrap(code, 235, 14, True)) * 19 + 18)
        for code, lines in action_lines
    ]
    action_height = max(100, 65 + sum(action_heights))
    table_y = 263 + chart_height
    action_y = table_y + table_height + 16
    content_height = action_y + action_height + 56
    image = Image.new('RGBA', (width, content_height + 112), 'white')
    draw = ImageDraw.Draw(image)

    def text(x, y, value, size=18, color=TEXT, bold=False):
        draw.text((x, y), str(value), font=font(size, bold), fill=color)

    def box(x, y, w, h, fill='white'):
        draw.rounded_rectangle((x, y, x + w, y + h), radius=9,
                               fill=fill, outline=GREY, width=2)

    draw.rectangle((0, 0, 1600, 110), fill=DARK)
    draw.rectangle((0, 0, 9, 110), fill=GOLD)
    tractor = BASE_DIR / 'trator_cabecalho.png'
    if tractor.exists():
        with Image.open(tractor) as source:
            photo = source.convert('RGBA').resize((350, 110))
        image.alpha_composite(photo, (880, 0))
    draw.rounded_rectangle((29, 7, 123, 103), radius=9, fill='white')
    paste_logo(image, 'imagem - csc.png', 85, 85, 34, 12)
    draw.line((145, 14, 145, 99), fill='#93B9A2', width=2)
    text(169, 10, 'MONITORAMENTO DE ALERTAS', 30, 'white', True)
    text(170, 52, f"JOHN DEERE {data['modelo']} | Ano {data['ano']}",
         18, '#F0F7F1')
    text(170, 79, f"Cliente: {data['cliente']} | Chassi: {data['chassi']}",
         15, '#E0EDE5')
    draw.rectangle((1232, 0, 1600, 110), fill=DARK)
    draw.polygon([(1555, 0), (1600, 0), (1600, 110), (1510, 110)], fill=GOLD)
    text(1250, 22, 'REGISTRO DO RELATÓRIO', 15, '#D8E8DF', True)
    text(1250, 54, data['registro'], 18, 'white')

    latest = max((a['horimetro'] for a in alerts if a['horimetro'] is not None),
                 default=None)
    kpis = [
        ('DTCs NO DOCUMENTO', data['dtc_declarados'] if data['dtc_declarados'] is not None
         else sum(a['tipo'] == 'DTC' for a in alerts)),
        ('OCORRÊNCIAS REGISTRADAS', sum(a['ocorrencias'] or 0 for a in alerts)),
        ('TÍQUETES EM ANDAMENTO', data['tickets'] if data['tickets'] is not None else 'N/D'),
        ('MAIOR HORÍMETRO REGISTRADO', hours(latest)),
    ]
    for i, (label, value) in enumerate(kpis):
        x = 24 + i * 396
        box(x, 129, 373, 101, LIGHT)
        draw.rectangle((x, 137, x + 6, 223), fill=GREEN if i < 2 else GOLD)
        text(x + 20, 147, label, 15, MUTED, True)
        text(x + 20, 177, value, 29, DARK, True)

    box(24, 247, 960, chart_height)
    box(1000, 247, 576, chart_height)
    text(45, 263, 'OCORRÊNCIAS POR CÓDIGO / TIPO', 21, DARK, True)
    max_count = max([a['ocorrencias'] or 0 for a in alerts] or [1]) or 1
    for i, alert in enumerate(alerts):
        y = 305 + i * 44
        label = f'Expert Alert {i + 1}' if alert['tipo'] == 'Expert Alert' else alert['codigo']
        text(45, y, label, 15)
        draw.rounded_rectangle((305, y + 4, 891, y + 25), radius=4, fill=GREY)
        bar_width = round(586 * (alert['ocorrencias'] or 0) / max_count)
        if bar_width:
            draw.rounded_rectangle((305, y + 4, 305 + bar_width, y + 25),
                                   radius=4, fill=color_for(alert['severidade']))
        text(907, y, alert['ocorrencias'] if alert['ocorrencias'] is not None
             else 'N/D', 17, DARK, True)
    text(1021, 263, 'STATUS DOS ALERTAS', 21, DARK, True)
    for i, (label, value) in enumerate(data['status'].items()):
        y = 307 + i * 47
        box(1022, y, 532, 39, LIGHT)
        text(1040, y + 8, label, 17)
        text(1504, y + 8, value if value is not None else 'N/D', 19, DARK, True)
    text(1022, chart_height + 199, 'GRAVIDADE / SEVERIDADE', 15, DARK, True)
    for i, (label, col) in enumerate([
        ('Informação', '#1785C1'), ('Serviço / Atenção', '#E6A900'),
        ('Parada / Crítico / Alto', '#D83A3A'),
    ]):
        x = 1022 + i * 173
        draw.ellipse((x, chart_height + 227, x + 15, chart_height + 242), fill=col)
        text(x + 22, chart_height + 223, label, 14)

    box(24, table_y, 1552, table_height)
    text(44, table_y + 14, 'DETALHAMENTO DE TODOS OS ALERTAS', 21, DARK, True)
    draw.rectangle((42, table_y + 53, 1558, table_y + 88), fill=GREY)
    for x, label in [
        (53, 'Código / tipo'), (343, 'Descrição completa'), (1048, 'Gravidade'),
        (1190, 'Ocorr.'), (1268, 'Última ocorrência'), (1450, 'Horímetro'),
    ]:
        text(x, table_y + 62, label, 14, DARK, True)
    y = table_y + 91
    for i, alert in enumerate(alerts):
        h = heights[i]
        if i % 2 == 0:
            draw.rectangle((42, y, 1558, y + h - 2), fill='#F8FAF9')
        text(53, y + 11, 'Expert Alert' if alert['tipo'] == 'Expert Alert'
             else alert['codigo'], 15, DARK, True)
        for j, line in enumerate(rows[i]):
            text(343, y + 9 + j * 23, line, 15)
        severity = alert['severidade'] or 'Não identificada'
        text(1048, y + 11, severity, 15, color_for(severity), True)
        text(1190, y + 11, alert['ocorrencias'] if alert['ocorrencias'] is not None
             else 'N/D', 16, DARK, True)
        for j, line in enumerate(wrap(alert['ultima'], 172, 12)[:3]):
            text(1268, y + 8 + j * 17, line, 12)
        text(1450, y + 11, hours(alert['horimetro']), 13)
        y += h

    box(24, action_y, 1552, action_height, LIGHT)
    text(44, action_y + 13, 'ORIENTAÇÕES PRESENTES NOS ALERTAS', 21, DARK, True)
    y = action_y + 54
    if not action_lines:
        text(46, y, 'Nenhuma orientação após o traço foi identificada no documento.', 17)
    for (code, lines), h in zip(action_lines, action_heights):
        draw.rectangle((44, y - 1, 50, y + h - 12), fill=GREEN)
        for j, line in enumerate(wrap(code, 235, 14, True)):
            text(66, y + j * 19, line, 14, DARK, True)
        for j, line in enumerate(lines):
            text(329, y + j * 24, line, 16)
        y += h
    text(27, content_height - 28,
         'Fonte: PDF Service Center. As cores representam a severidade lida no documento.',
         13, MUTED)
    draw.line((25, content_height + 1, width - 25, content_height + 1),
              fill=GREY, width=2)
    paste_logo(image, 'Marca-Horizontal---Alvorada 1.png', 750, 84,
               (width - 750) // 2, content_height + 14)
    output = io.BytesIO()
    image.convert('RGB').save(output, format='PNG')
    return output.getvalue()


def main():
    st.title('Relatório de DTCs e Expert Alerts')
    upload = st.file_uploader('PDF do Service Center', type=['pdf'], key='dtc_pdf')
    if upload is None:
        return
    try:
        data = read_pdf(upload.getvalue())
        # Diagnóstico temporário da extração no deploy
        with fitz.open(stream=upload.getvalue(), filetype="pdf") as doc:
            texto_pdf = "\n".join(
                pagina.get_text(sort=True) for pagina in doc
            )

        st.write("### Diagnóstico da extração")
        st.write("Caracteres lidos:", len(texto_pdf))
        st.write("DTCs identificados:", sum(
            a["tipo"] == "DTC" for a in data["alertas"]
        ))
        st.write("Expert Alerts identificados:", sum(
            a["tipo"] == "Expert Alert" for a in data["alertas"]
        ))

        with st.expander("Texto extraído"):
            st.text(texto_pdf[:5000])
    except Exception as error:
        st.error(f'Falha na leitura do PDF: {error}')
        return

    # Somente o resumo e a imagem. Sem campos editáveis e sem expansores.
    alerts = data['alertas']
    dtc_count = sum(a['tipo'] == 'DTC' for a in alerts)
    expert_count = sum(a['tipo'] == 'Expert Alert' for a in alerts)
    total_ocorrencias = sum(a['ocorrencias'] or 0 for a in alerts)
    st.write(
        f'**Extraído:** {dtc_count} DTCs | '
        f'{expert_count} Expert Alerts | {total_ocorrencias} ocorrências.'
    )
    if data['dtc_declarados'] is not None and dtc_count != data['dtc_declarados']:
        st.error('Divergência na quantidade de DTCs. Confira o PDF.')
    if data['expert_declarados'] is not None and expert_count != data['expert_declarados']:
        st.error('Divergência na quantidade de Expert Alerts. Confira o PDF.')
    for alert in alerts:
        if str(alert.get('severidade') or '').strip().casefold() in (
            '', 'não identificada', 'nao identificada'
        ):
            st.warning(f"Gravidade não identificada: {alert['codigo']}.")

    actions = []
    for alert in alerts:
        _, guides = split_guidance(
            alert['descricao'], alert['tipo'] == 'Expert Alert'
        )
        for guide in guides:
            if guide.strip():
                actions.append((alert['codigo'], guide.strip()))
    try:
        png = make_png(data, alerts, actions)
    except Exception as error:
        st.error(f'Falha ao gerar imagem: {error}')
        return
    st.image(png, caption='Imagem completa', use_container_width=True)
    safe = re.sub(r'[^A-Za-z0-9]', '_', data['chassi'])
    st.download_button(
        'Baixar relatório PNG', png,
        file_name=f'Monitoramento_{safe}.png',
        mime='image/png', key='dtc_download'
    )


if __name__ == '__main__':
    main()
