"""Relatorio Service Center em PNG unico. Streamlit + PyMuPDF + Pillow.
Arquivos na mesma pasta: DejaVuSans.ttf, DejaVuSans-Bold.ttf,
imagem - csc.png, Marca-Horizontal---Alvorada 1.png, trator_cabecalho.png.
"""
import io
import re
from pathlib import Path

import fitz
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
GREEN, DARK, TEXT = '#188038', '#173D2A', '#21362D'
MUTED, LIGHT, GREY, GOLD = '#63766E', '#F3F6F5', '#E4EBE8', '#F2C230'
SEVERITY = {
    'informação': '#1785C1', 'serviço': '#E6A900', 'parada': '#D83A3A',
    'crítico': '#D83A3A', 'alto': '#D83A3A', 'atenção': '#E6A900',
    'médio': '#E6A900', 'medio': '#E6A900', 'baixo': '#1785C1',
    'não identificada': '#71818A', 'nao identificada': '#71818A',
}
OPTIONS_SEVERITY = [
    'Informação', 'Serviço', 'Parada', 'Crítico', 'Alto',
    'Atenção', 'Médio', 'Baixo', 'Não identificada',
]


def font(size, bold=False):
    name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    path = BASE_DIR / name
    if not path.is_file():
        raise FileNotFoundError(f'Fonte ausente: {name}. Inclua no GitHub.')
    return ImageFont.truetype(str(path), size)


def severity_key(value):
    return re.sub(r'\s+', ' ', str(value or '').strip()).casefold()


def color_for(severity, alert_type=None):
    return SEVERITY.get(severity_key(severity), '#71818A')


def split_guidance(value, is_expert=False):
    value = re.sub(r'\s+', ' ', value or '').strip()
    if is_expert or ' - ' not in value:
        return value, []
    name, guide = value.split(' - ', 1)
    return name.strip(), [guide.strip()] if guide.strip() else []


def extract_customer(raw):
    """Usa a area de contato e evita depender da presenca de RS no endereco."""
    # Primeira opcao: linha em caixa alta imediatamente antes de um endereco.
    lines = [line.strip() for line in raw.splitlines()]
    start = next((i for i, line in enumerate(lines) if 'Visão geral' in line), 0)
    end = next((i for i in range(start + 1, len(lines))
                if 'Histórico de conversação' in lines[i]), len(lines))
    section = lines[start:end]
    ignored = ('VISÃO GERAL', 'MANUTENÇÃO', 'MONITOR', 'DIAGNOSTICAR',
               'JOHN DEERE', 'SERVICE CENTER', 'ESTRADA', 'RUA', 'AVENIDA',
               'RODOVIA', 'BR ', 'RS ', 'ALERTAS', 'CLIENTE', 'CHASSI')
    for i, line in enumerate(section):
        normalized = line.upper()
        if (len(line.split()) >= 2 and line == normalized
                and re.fullmatch(r'[A-ZÁÀÂÃÉÊÍÓÔÕÚÇÜ\s]+', line)
                and not any(token in normalized for token in ignored)):
            # Prefere nomes proximos de endereco ou contato.
            nearby = ' '.join(section[i + 1:i + 5]).upper()
            if any(token in nearby for token in ('ESTRADA', 'RUA', 'AVENIDA', 'RODOVIA',
                                                 '@', 'RS ', 'BR ', 'CEP')):
                return line
    # Formato alternativo: nome em caixa alta antes de endereco, mesmo sem UF.
    pattern = re.search(
        r'(?m)^\s*([A-ZÁÀÂÃÉÊÍÓÔÕÚÇÜ][A-ZÁÀÂÃÉÊÍÓÔÕÚÇÜ ]{5,})\s*\n'
        r'\s*(?:ESTRADA|RUA|AVENIDA|RODOVIA|AV\.|BR\s|RS\s)[^\n]*', raw,
        re.IGNORECASE,
    )
    return pattern.group(1).strip() if pattern else 'Não identificado'


def read_pdf(blob):
    pdf = fitz.open(stream=blob, filetype='pdf')
    pages = [page.get_text(sort=True) for page in pdf]
    raw = '\n'.join(pages)
    date_match = re.search(r'\d{2}/\d{2}/\d{4},\s*\d{2}:\d{2}', raw)
    chassis_match = re.search(r'\b1[A-Z0-9]{16}\b', raw)
    model_match = re.search(r'\b(20\d{2})\s+JOHN DEERE\s+([^\n]+)', raw)
    status = {}
    for label, key in [('Aberto', 'Aberto'), ('Em andamento', 'Em andamento'),
                       ('Adiado e Dispensado', 'Adiado / dispensado'),
                       ('Concluído', 'Concluído')]:
        match = re.search(re.escape(label) + r'\s*\((\d+)\)', raw)
        status[key] = int(match.group(1)) if match else None
    totals = re.search(r'Alertas\s+Em andamento\s+(\d+)\s+DTCs?\s+'
                       r'(\d+)\s+Expert Alerts?', raw, re.I)
    if not totals:
        totals = re.search(r'Alertas\s+(\d+)\s+DTCs?\s+'
                           r'(\d+)\s+Expert Alerts?', raw, re.I)
    if totals:
        declared_dtc, declared_expert = map(int, totals.groups())
    else:
        fallback = re.search(r'Alertas\s+Em andamento\s+(\d+)\s+DTCs?', raw, re.I)
        declared_dtc = int(fallback.group(1)) if fallback else None
        declared_expert = None
    ticket_match = re.search(r'Tíquetes\s+(\d+)\s+Em andamento', raw)
    cleaned = []
    for page in pages:
        page = re.sub(r'(?m)^\s*\d{2}/\d{2}/\d{4},\s*\d{2}:\d{2}\s+'
                      r'1[A-Z0-9]{16}\s*$', '', page)
        page = re.sub(r'(?m)^\s*https?://servicecenter\.deere\.com/equipment/[^\n]+', '', page)
        page = re.sub(r'(?m)^\s*Copyright ©[^\n]*', '', page)
        cleaned.append(page)
    body = '\n'.join(cleaned)
    if 'Alertas' in body:
        body = body.split('Alertas', 1)[1]
        body = re.split(r'PMPs\s*-\s*Programas', body)[0]
    labels = r'Informação|Serviço|Parada|Crítico|Alto|Atenção|Médio|Medio|Baixo'
    dtc_pattern = re.compile(
        rf'(?m)^[ \t]*(?P<code>[A-Z]{{2,4}}\d?[ \t]+\d{{6}}[.,]\d{{2}})'
        rf'[ \t]+(?P<severity>{labels})[ \t]*$', re.I,
    )
    expert_pattern = re.compile(
        rf'(?P<name>[^\n]{{5,}}?)\s+(?P<severity>{labels})\s+Categoria\s+'
        rf'(?:Total de ocorrências\s+)?Expert Alert\s*[–-]\s+'
        rf'(?P<category>.*?)\s+(?P<count>\d+)\s+Última ocorrência\s+'
        rf'(?:Solução\s+)?(?P<last>\d{{1,2}} de .*?BRT)\s*\|\s*'
        rf'(?P<hour>\d+[.,]\d+)', re.I | re.S,
    )
    matches = []
    for match in dtc_pattern.finditer(body):
        matches.append(dict(start=match.start(), end=match.end(),
                            code=match.group('code').replace(',', '.').strip(),
                            severity=match.group('severity').strip(), type='DTC'))
    for match in expert_pattern.finditer(body):
        matches.append(dict(start=match.start(), end=match.end(),
                            code=match.group('name').strip(),
                            severity=match.group('severity').strip(), type='Expert Alert',
                            count=int(match.group('count')),
                            last=match.group('last').strip(),
                            hour=float(match.group('hour').replace(',', '.'))))
    matches.sort(key=lambda item: item['start'])
    alerts = []
    for index, item in enumerate(matches):
        if item['type'] == 'Expert Alert':
            alerts.append(dict(codigo=item['code'], tipo='Expert Alert',
                               severidade=item['severity'], descricao=item['code'],
                               ocorrencias=item['count'], ultima=item['last'],
                               horimetro=item['hour']))
            continue
        next_start = matches[index + 1]['start'] if index + 1 < len(matches) else len(body)
        block = body[item['end']:next_start]
        description = re.sub(r'\s+', ' ', block.split('Total de ocorrências', 1)[0]).strip()
        description = re.sub(r'^[A-Z]{2,4}\d?\s+\d{6}[.,]\d{2}\s*', '', description)
        detail = re.search(r'Total de ocorrências\s+Última ocorrência\s*'
                           r'(\d+)\s+(\d{1,2} de [^\n|]+?BRT)\s*\|\s*'
                           r'(\d+[.,]\d+)', block)
        alerts.append(dict(codigo=item['code'], tipo='DTC',
                           severidade=item['severity'], descricao=description,
                           ocorrencias=int(detail.group(1)) if detail else None,
                           ultima=detail.group(2).strip() if detail else 'Não identificada',
                           horimetro=float(detail.group(3).replace(',', '.')) if detail else None))
    return dict(cliente=extract_customer(raw),
                chassi=chassis_match.group() if chassis_match else 'Não identificado',
                modelo=model_match.group(2).strip() if model_match else 'Não identificado',
                ano=model_match.group(1) if model_match else '',
                registro=date_match.group() if date_match else 'Não identificado',
                status=status, tickets=int(ticket_match.group(1)) if ticket_match else None,
                dtc_declarados=declared_dtc, expert_declarados=declared_expert,
                alertas=alerts, paginas=len(pdf))


def hours(value):
    if value is None:
        return 'N/D'
    return f'{value:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.') + ' h'


def paste_logo(image, filename, max_width, max_height, x, y):
    path = BASE_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(f'Imagem ausente: {filename}. Adicione ao GitHub.')
    with Image.open(path) as source:
        logo = source.convert('RGBA')
    logo.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)
    image.alpha_composite(logo, (x + (max_width - logo.width) // 2,
                                 y + (max_height - logo.height) // 2))


def make_png(data, alerts, actions):
    width = 1600
    probe = ImageDraw.Draw(Image.new('RGB', (1, 1)))

    def wrap(value, max_width, size=16, bold=False):
        lines, current = [], ''
        selected_font = font(size, bold)
        for word in str(value).split():
            candidate = (current + ' ' + word).strip()
            if probe.textbbox((0, 0), candidate, font=selected_font)[2] <= max_width:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines or ['']

    chart_height = max(340, 105 + len(alerts) * 44)
    row_lines = [wrap(split_guidance(a['descricao'], a['tipo'] == 'Expert Alert')[0], 665, 15)
                 for a in alerts]
    row_heights = [max(57, len(lines) * 23 + 17) for lines in row_lines]
    table_height = 90 + sum(row_heights) if alerts else 147
    action_lines = [(code, wrap(guide, 1160, 16)) for code, guide in actions]
    action_heights = [max(51, len(lines) * 24 + 20,
                          len(wrap(code, 235, 14, True)) * 19 + 18)
                      for code, lines in action_lines]
    action_height = max(100, 65 + sum(action_heights))
    table_y = 247 + chart_height + 16
    action_y = table_y + table_height + 16
    image_height = action_y + action_height + 56
    footer_height = 112
    image = Image.new('RGBA', (width, image_height + footer_height), 'white')
    draw = ImageDraw.Draw(image)

    def text(x, y, value, size=18, color=TEXT, bold=False):
        draw.text((x, y), str(value), font=font(size, bold), fill=color)

    def box(x, y, w, h, fill='white', radius=9):
        draw.rounded_rectangle((x, y, x + w, y + h), radius=radius,
                               fill=fill, outline=GREY, width=2)

    # Cabeçalho: CSC à esquerda, trator ao centro-direita e data à direita.
    draw.rectangle((0, 0, width, 110), fill=DARK)
    draw.rectangle((0, 0, 9, 110), fill=GOLD)
    tractor_path = BASE_DIR / 'trator_cabecalho.png'
    if tractor_path.is_file():
        with Image.open(tractor_path) as source:
            tractor = source.convert('RGBA').resize((350, 110), Image.Resampling.LANCZOS)
        image.alpha_composite(tractor, (880, 0))
        fade = Image.new('RGBA', (350, 110))
        pixels = fade.load()
        for x in range(350):
            alpha = int(255 * max(0, 1 - x / 105))
            for y in range(110):
                pixels[x, y] = (23, 61, 42, alpha)
        image.alpha_composite(fade, (880, 0))
    draw.rounded_rectangle((29, 7, 123, 103), radius=9, fill='white')
    paste_logo(image, 'imagem - csc.png', 85, 85, 34, 12)
    draw.line((145, 14, 145, 99), fill='#93B9A2', width=2)
    text(169, 10, 'MONITORAMENTO DE ALERTAS', 30, 'white', True)
    text(170, 52, f"JOHN DEERE {data['modelo']} | Ano {data['ano']}", 18, '#F0F7F1')
    text(170, 79, f"Cliente: {data['cliente']} | Chassi: {data['chassi']}", 15, '#E0EDE5')
    draw.rectangle((1232, 0, 1600, 110), fill=DARK)
    draw.polygon([(1555, 0), (1600, 0), (1600, 110), (1510, 110)], fill=GOLD)
    text(1250, 22, 'REGISTRO DO RELATÓRIO', 15, '#D8E8DF', True)
    text(1250, 54, data['registro'], 18, 'white')

    latest_hour = max((a['horimetro'] for a in alerts if a['horimetro'] is not None),
                      default=None)
    kpis = [
        ('DTCs NO DOCUMENTO', data['dtc_declarados'] if data['dtc_declarados'] is not None
         else sum(a['tipo'] == 'DTC' for a in alerts)),
        ('OCORRÊNCIAS REGISTRADAS', sum(a['ocorrencias'] or 0 for a in alerts)),
        ('TÍQUETES EM ANDAMENTO', data['tickets'] if data['tickets'] is not None else 'N/D'),
        ('MAIOR HORÍMETRO REGISTRADO', hours(latest_hour)),
    ]
    for index, (label, value) in enumerate(kpis):
        x = 24 + index * 396
        box(x, 129, 373, 101, LIGHT)
        draw.rectangle((x, 137, x + 6, 223), fill=GREEN if index < 2 else GOLD)
        text(x + 20, 147, label, 15, MUTED, True)
        text(x + 20, 177, value, 29, DARK, True)

    box(24, 247, 960, chart_height)
    box(1000, 247, 576, chart_height)
    text(45, 263, 'OCORRÊNCIAS POR CÓDIGO / TIPO', 21, DARK, True)
    max_count = max([a['ocorrencias'] or 0 for a in alerts] or [1]) or 1
    for index, alert in enumerate(alerts):
        y = 305 + index * 44
        label = f'Expert Alert {index + 1}' if alert['tipo'] == 'Expert Alert' else alert['codigo']
        text(45, y, label, 15)
        draw.rounded_rectangle((305, y + 4, 891, y + 25), radius=4, fill=GREY)
        bar_width = round(586 * (alert['ocorrencias'] or 0) / max_count)
        if bar_width:
            draw.rounded_rectangle((305, y + 4, 305 + bar_width, y + 25),
                                   radius=4, fill=color_for(alert['severidade']))
        text(907, y, alert['ocorrencias'] if alert['ocorrencias'] is not None else 'N/D',
             17, DARK, True)
    text(1021, 263, 'STATUS DOS ALERTAS', 21, DARK, True)
    for index, (label, value) in enumerate(data['status'].items()):
        y = 307 + index * 47
        box(1022, y, 532, 39, LIGHT, 4)
        text(1040, y + 8, label, 17)
        text(1504, y + 8, value if value is not None else 'N/D', 19, DARK, True)
    text(1022, chart_height + 199, 'GRAVIDADE / SEVERIDADE', 15, DARK, True)
    for index, (label, color) in enumerate([
        ('Informação', '#1785C1'), ('Serviço / Atenção', '#E6A900'),
        ('Parada / Crítico / Alto', '#D83A3A'),
    ]):
        x = 1022 + index * 173
        draw.ellipse((x, chart_height + 227, x + 15, chart_height + 242), fill=color)
        text(x + 22, chart_height + 223, label, 14)

    box(24, table_y, 1552, table_height)
    text(44, table_y + 14, 'DETALHAMENTO DE TODOS OS ALERTAS', 21, DARK, True)
    draw.rectangle((42, table_y + 53, 1558, table_y + 88), fill=GREY)
    for x, label in [(53, 'Código / tipo'), (343, 'Descrição completa'),
                     (1048, 'Gravidade'), (1190, 'Ocorr.'),
                     (1268, 'Última ocorrência'), (1450, 'Horímetro')]:
        text(x, table_y + 62, label, 14, DARK, True)
    y = table_y + 91
    for index, alert in enumerate(alerts):
        row_height = row_heights[index]
        if index % 2 == 0:
            draw.rectangle((42, y, 1558, y + row_height - 2), fill='#F8FAF9')
        code_label = 'Expert Alert' if alert['tipo'] == 'Expert Alert' else alert['codigo']
        text(53, y + 11, code_label, 15, DARK, True)
        for line_index, line in enumerate(row_lines[index]):
            text(343, y + 9 + line_index * 23, line, 15)
        severity = alert['severidade'] or 'Não identificada'
        text(1048, y + 11, severity, 15, color_for(severity), True)
        text(1190, y + 11, alert['ocorrencias'] if alert['ocorrencias'] is not None
             else 'N/D', 16, DARK, True)
        for line_index, line in enumerate(wrap(alert['ultima'], 172, 12)[:3]):
            text(1268, y + 8 + line_index * 17, line, 12)
        text(1450, y + 11, hours(alert['horimetro']), 13)
        y += row_height

    box(24, action_y, 1552, action_height, LIGHT)
    text(44, action_y + 13, 'ORIENTAÇÕES PRESENTES NOS ALERTAS', 21, DARK, True)
    y = action_y + 54
    if not action_lines:
        text(46, y, 'Nenhuma orientação após o traço foi identificada no documento.', 17)
    for (code, lines), row_height in zip(action_lines, action_heights):
        draw.rectangle((44, y - 1, 50, y + row_height - 12), fill=GREEN)
        for line_index, line in enumerate(wrap(code, 235, 14, True)):
            text(66, y + line_index * 19, line, 14, DARK, True)
        for line_index, line in enumerate(lines):
            text(329, y + line_index * 24, line, 16)
        y += row_height
    text(27, image_height - 28,
         'Fonte: PDF Service Center. As cores representam a severidade lida no documento.',
         13, MUTED)
    draw.line((25, image_height + 1, width - 25, image_height + 1), fill=GREY, width=2)
    paste_logo(image, 'Marca-Horizontal---Alvorada 1.png', 750, 84,
               (width - 750) // 2, image_height + 14)
    output = io.BytesIO()
    image.convert('RGB').save(output, format='PNG')
    return output.getvalue()


def main():
    st.set_page_config(page_title='Monitoramento de alertas', layout='wide')
    st.title('Relatório de DTCs e Expert Alerts')
    upload = st.file_uploader('PDF do Service Center', type=['pdf'])
    if not upload:
        return
    try:
        data = read_pdf(upload.getvalue())
    except Exception as error:
        st.error(f'Falha na leitura do PDF: {error}')
        return
    col1, col2, col3 = st.columns(3)
    data['cliente'] = col1.text_input('Cliente', data['cliente'])
    data['modelo'] = col2.text_input('Modelo', data['modelo'])
    data['chassi'] = col3.text_input('Chassi', data['chassi'])
    alerts = []
    for index, original in enumerate(data['alertas']):
        alert = original.copy()
        original_severity = str(alert.get('severidade') or 'Não identificada').strip()
        with st.expander(f"{alert['codigo']} | {original_severity} | {alert['ocorrencias']} ocorrências"):
            alert['descricao'] = st.text_area('Texto original: nome - orientações',
                                              alert['descricao'], key=f'description_{index}')
            col1, col2, col3, col4 = st.columns(4)
            options = OPTIONS_SEVERITY.copy()
            if severity_key(original_severity) not in [severity_key(x) for x in options]:
                options.append(original_severity)
            selected_index = next((i for i, x in enumerate(options)
                                   if severity_key(x) == severity_key(original_severity)),
                                  len(options) - 1)
            alert['severidade'] = col1.selectbox('Gravidade na fonte', options,
                                                 index=selected_index, key=f'severity_{index}')
            alert['ocorrencias'] = col2.number_input('Ocorrências', min_value=0,
                                                      value=int(alert['ocorrencias'] or 0),
                                                      key=f'occurrences_{index}')
            alert['ultima'] = col3.text_input('Última ocorrência', alert['ultima'],
                                               key=f'last_{index}')
            alert['horimetro'] = col4.number_input('Horímetro', min_value=0.0,
                                                    value=float(alert['horimetro'] or 0),
                                                    key=f'hourmeter_{index}')
        alerts.append(alert)
    dtc_count = sum(a['tipo'] == 'DTC' for a in alerts)
    expert_count = sum(a['tipo'] == 'Expert Alert' for a in alerts)
    st.write(f"**Extraídos:** {dtc_count} DTCs, {expert_count} Expert Alerts e "
             f"{sum(a['ocorrencias'] or 0 for a in alerts)} ocorrências.")
    if data['dtc_declarados'] is not None and dtc_count != data['dtc_declarados']:
        st.error(f"Divergência: PDF informa {data['dtc_declarados']} DTCs, "
                 f"mas foram extraídos {dtc_count}. Revise antes do envio.")
    if data['expert_declarados'] is not None and expert_count != data['expert_declarados']:
        st.error(f"Divergência: PDF informa {data['expert_declarados']} Expert Alerts, "
                 f"mas foram extraídos {expert_count}. Revise antes do envio.")
    for alert in alerts:
        if severity_key(alert['severidade']) in {'não identificada', 'nao identificada', ''}:
            st.warning(f"Gravidade não identificada: {alert['codigo']}. Confira no PDF.")
    actions = []
    st.subheader('Orientações identificadas após o traço')
    for index, alert in enumerate(alerts):
        _, guides = split_guidance(alert['descricao'], alert['tipo'] == 'Expert Alert')
        for guide_index, guide in enumerate(guides):
            updated = st.text_area(f"{alert['codigo']} | Orientação", guide,
                                   key=f'action_{index}_{guide_index}')
            if updated.strip():
                actions.append((alert['codigo'], updated.strip()))
    try:
        png = make_png(data, alerts, actions)
    except (FileNotFoundError, OSError) as error:
        st.error(f'Não foi possível gerar a imagem: {error}')
        return
    st.image(png, caption='Imagem completa', use_container_width=True)
    safe_chassis = re.sub(r'[^A-Za-z0-9]', '_', data['chassi'])
    st.download_button('Baixar relatório PNG', png,
                       file_name=f'Monitoramento_{safe_chassis}.png',
                       mime='image/png', type='primary')


if __name__ == '__main__':
    main()
