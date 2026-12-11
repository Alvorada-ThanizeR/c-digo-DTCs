"""Altera somente a interface main() de dtc_alertas.py.
Mantem as funcoes de extracao e desenho existentes sem modificacao.
"""
from pathlib import Path

arquivo = Path(__file__).resolve().parent / 'dtc_alertas.py'
if not arquivo.exists():
    raise FileNotFoundError('Coloque este script na mesma pasta do dtc_alertas.py')
texto = arquivo.read_text(encoding='utf-8')
inicio = texto.find('\ndef main():')
if inicio < 0:
    raise ValueError('A funcao main() nao foi encontrada. Nenhuma alteracao realizada.')

nova_interface = '''
def main():
    st.title('Relatório de DTCs e Expert Alerts')
    upload = st.file_uploader('PDF do Service Center', type=['pdf'], key='dtc_pdf')
    if upload is None:
        return

    try:
        data = read_pdf(upload.getvalue())
    except Exception as error:
        st.error(f'Falha na leitura do PDF: {error}')
        return

    # Somente o resumo da extracao, sem campos editaveis ou expansores.
    alerts = data['alertas']
    dtc_count = sum(a['tipo'] == 'DTC' for a in alerts)
    expert_count = sum(a['tipo'] == 'Expert Alert' for a in alerts)
    total_ocorrencias = sum(a['ocorrencias'] or 0 for a in alerts)
    st.write(
        f'**Extraído:** {dtc_count} DTCs | '
        f'{expert_count} Expert Alerts | '
        f'{total_ocorrencias} ocorrências.'
    )

    if data['dtc_declarados'] is not None and dtc_count != data['dtc_declarados']:
        st.error('A quantidade de DTCs extraídos difere do PDF. Confira antes de enviar.')
    if data['expert_declarados'] is not None and expert_count != data['expert_declarados']:
        st.error('A quantidade de Expert Alerts extraídos difere do PDF. Confira antes de enviar.')
    for alert in alerts:
        if str(alert.get('severidade') or '').strip().casefold() in (
            '', 'não identificada', 'nao identificada'
        ):
            st.warning(f"Gravidade não identificada: {alert['codigo']}.")

    # Mantem a separacao entre nome e orientacoes da versao existente.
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
        st.error(f'Não foi possível gerar a imagem: {error}')
        return

    st.image(png, caption='Relatório completo', use_container_width=True)
    safe_chassis = re.sub(r'[^A-Za-z0-9]', '_', data['chassi'])
    st.download_button(
        'Baixar relatório PNG', png,
        file_name=f'Monitoramento_{safe_chassis}.png',
        mime='image/png', key='dtc_download'
    )


if __name__ == '__main__':
    main()
'''
# A interface main() e a ultima funcao do arquivo. Salva copia antes.
backup = arquivo.with_name('dtc_alertas_backup.py')
backup.write_text(texto, encoding='utf-8')
arquivo.write_text(texto[:inicio] + '\n' + nova_interface, encoding='utf-8')
print('Interface atualizada. Backup salvo em dtc_alertas_backup.py')
