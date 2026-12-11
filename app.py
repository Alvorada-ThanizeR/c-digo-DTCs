import streamlit as st
import dtc_alertas
import manutencao

st.set_page_config(page_title='Relatórios CSC', layout='wide')
aba1, aba2 = st.tabs(['DTCs e Expert Alerts', 'Plano de manutenção'])
with aba1:
    dtc_alertas.main()
with aba2:
    manutencao.main()
