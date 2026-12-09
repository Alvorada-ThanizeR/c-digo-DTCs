"""Streamlit: PDF Service Center -> uma imagem PNG com TODOS os alertas.
Instalar: pip install streamlit pymupdf pillow
Executar: streamlit run streamlit_dashboard_corrigido.py
"""
import io
import re
from pathlib import Path
import fitz
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

BG='#10191E'; CARD='#1B272E'; LINE='#304049'; WHITE='#F4F7F8'; MUTED='#A9B9C0'
GREEN='#62AD45'; BLUE='#39A8F2'; YELLOW='#FFBE35'; RED='#FF4B4B'
FONT_PATHS=[('C:/Windows/Fonts/arial.ttf','C:/Windows/Fonts/arialbd.ttf'),('C:/Windows/Fonts/segoeui.ttf','C:/Windows/Fonts/segoeuib.ttf'),('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')]
def font(size,bold=False):
    for reg,heavy in FONT_PATHS:
        p=heavy if bold else reg
        if Path(p).is_file():return ImageFont.truetype(p,size)
    try:return ImageFont.truetype('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf',size)
    except OSError:return ImageFont.load_default(size=size)

def read_pdf(blob):
    pdf=fitz.open(stream=blob,filetype='pdf')
    raw='\n'.join(p.get_text(sort=True) for p in pdf)
    source_date=re.search(r'(\d{2}/\d{2}/\d{4},\s*\d{2}:\d{2})',raw)
    # Remove cabeçalhos/rodapés repetidos, preservando dados que atravessam páginas.
    raw=re.sub(r'https?://servicecenter\.deere\.com/equipment/\S+[^\n]*','',raw)
    raw=re.sub(r'(?m)^\s*\d{2}/\d{2}/\d{4},\s*\d{2}:\d{2}\s+1[A-Z0-9]{16}\s*$','',raw)
    raw=re.sub(r'(?m)^\s*Copyright ©[^\n]+','',raw)
    ch=re.search(r'\b(1[A-Z0-9]{16})\b',raw)
    model=re.search(r'\b(20\d{2})\s+JOHN DEERE\s+([^\n]+)',raw)
    # Nome do cliente é a linha após o contato secundário, antes do endereço.
    client=re.search(r'(?m)^\s*([A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][A-ZÁÀÂÃÉÊÍÓÔÕÚÇ ]{5,})\s*\n\s*([^\n]+)\n\s*[^\n]*\bRS\b',raw)
    reg=source_date
    warranty=re.search(r'Informações de garantia\s+(\d+)\s+Expirado',raw)
    counts=re.search(r'Alertas\s+(\d+)\s+DTCs?\s+(\d+)\s+Expert Alerts?',raw)
    status={}
    for label,key in [('Aberto','aberto'),('Em andamento','andamento'),('Adiado e Dispensado','adiado'),('Concluído','concluido')]:
        m=re.search(re.escape(label)+r'\s*\((\d+)\)',raw)
        status[key]=int(m.group(1)) if m else None
    ticket=re.search(r'Tíquetes\s+(\d+)\s+Em andamento',raw)
    # A lista termina antes de PMPs, e cada registro é dividido por cabeçalho DTC ou Expert Alert.
    section=raw.split('Alertas',1)[-1]
    section=re.split(r'PMPs\s*-\s*Programas',section)[0]
    section=re.sub(r'\n\s*\n+','\n',section)
    code_head=r'(?m)^\s*([A-Z]{2,4}\d?\s+\d{6}\.\d{2})\s+(Informação|Serviço|Crítico|Atenção)\s*$'
    expert_head=r'(?m)^\s*(O Monitor 4600 Apresenta Baixo Desempenho em Algumas)\s*\n\s*(Condições)\s*\n\s*(Informação|Serviço)\s*$'
    matches=[]
    for m in re.finditer(code_head,section):matches.append((m.start(),m.end(),'dtc',m.group(1).strip(),m.group(2)))
    for m in re.finditer(expert_head,section):matches.append((m.start(),m.end(),'expert',m.group(1)+' '+m.group(2),m.group(3)))
    matches.sort(key=lambda x:x[0]); alerts=[]
    for i,(start,end,kind,name,sev) in enumerate(matches):
        block=section[end:matches[i+1][0] if i+1<len(matches) else len(section)]
        if kind=='dtc':
            desc=block.split('Total de ocorrências')[0]
            desc=re.sub(r'\s+',' ',desc).strip()
            if desc.startswith(name):desc=desc[len(name):].strip()
            m=re.search(r'Total de ocorrências\s+Última ocorrência\s*(\d+)\s+(\d{1,2} de [^\n|]+?BRT)\s*\|\s*(\d+[.,]\d+)',block)
            count=int(m.group(1)) if m else None
            date=m.group(2).strip() if m else 'Não informada'
            hour=float(m.group(3).replace(',','.')) if m else None
        else:
            desc='Expert Alert - Tempo de operação. Consultar solução interativa no Service Center.'
            m=re.search(r'Categoria\s+Total de ocorrências\s+Expert Alert\s*[–-]\s*Tempo de operação\s+(\d+)\s+Última ocorrência\s+Solução\s+(\d{1,2} de [^\n|]+?BRT)\s*\|\s*(\d+[.,]\d+)',block)
            count=int(m.group(1)) if m else None
            date=m.group(2).strip() if m else 'Não informada'
            hour=float(m.group(3).replace(',','.')) if m else None
        alerts.append({'codigo':name,'tipo':'Expert Alert' if kind=='expert' else 'DTC','severidade':sev,
                       'descricao':desc,'ocorrencias':count,'ultima':date,'horimetro':hour})
    return {'chassi':ch.group(1) if ch else 'Não identificado',
            'modelo':model.group(2).strip() if model else 'Não identificado','ano':model.group(1) if model else '',
            'cliente':client.group(1).strip() if client else 'Não identificado',
            'registro':reg.group(1) if reg else 'Não informado',
            'garantias':int(warranty.group(1)) if warranty else None,
            'tickets':int(ticket.group(1)) if ticket else None,
            'qtd_dtc':int(counts.group(1)) if counts else None,
            'qtd_expert':int(counts.group(2)) if counts else None,
            'status':status,'alertas':alerts}

def fmt_h(v):return f'{v:,.1f}'.replace(',','X').replace('.',',').replace('X','.')+' h' if v is not None else 'N/D'

def dashboard(data,alerts,notes=''):
    W=1920; rows=max(1,(len(alerts)+1)//2); H=785+rows*242
    im=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(im)
    def box(x,y,w,h):d.rounded_rectangle((x,y,x+w,y+h),radius=12,fill=CARD,outline=LINE,width=2)
    def measure(s,size=20,bold=False):return d.textbbox((0,0),str(s),font=font(size,bold))[2]
    def trim(s,w,size=20,bold=False):
        s=str(s)
        if measure(s,size,bold)<=w:return s
        while s and measure(s+'...',size,bold)>w:s=s[:-1]
        return s.rstrip()+'...'
    def txt(x,y,s,size=20,color=WHITE,bold=False,w=None):d.text((x,y),trim(s,w,size,bold) if w else str(s),font=font(size,bold),fill=color)
    def wrap(s,w,size=18,limit=4):
        out=[];line=''
        for word in str(s).split():
            trial=(line+' '+word).strip()
            if measure(trial,size)<=w:line=trial
            else:
                if line:out.append(line)
                line=word
        if line:out.append(line)
        if len(out)>limit:
            out=out[:limit];out[-1]=trim(out[-1]+'...',w,size)
        return out
    d.rounded_rectangle((25,20,80,75),radius=12,fill=GREEN)
    txt(38,29,'JD',25,'#102016',True)
    txt(95,20,'MONITORAMENTO DE ALERTAS',35,WHITE,True)
    txt(96,62,f"JOHN DEERE {data['modelo']}  |  Ano {data['ano']}",20,MUTED,w=1280)
    txt(1510,25,'REGISTRO DO SERVICE CENTER',16,MUTED,True)
    txt(1510,54,data['registro'],19)
    d.line((25,101,1895,101),fill=GREEN,width=3)
    box(25,117,1870,77)
    txt(46,128,'CLIENTE',16,MUTED,True);txt(46,153,data['cliente'],23,WHITE,True,440)
    txt(540,128,'CHASSI / EQUIPAMENTO',16,MUTED,True);txt(540,153,data['chassi'],23,WHITE,True)
    hours=max((a['horimetro'] for a in alerts if a['horimetro'] is not None),default=None)
    txt(1370,128,'MAIOR HORÍMETRO REGISTRADO',16,MUTED,True);txt(1370,153,fmt_h(hours),23,WHITE,True)
    kpis=[('DTCs NO DOCUMENTO',data['qtd_dtc'] if data['qtd_dtc'] is not None else sum(a['tipo']=='DTC' for a in alerts),RED),
          ('EXPERT ALERTS',data['qtd_expert'] if data['qtd_expert'] is not None else sum(a['tipo']=='Expert Alert' for a in alerts),YELLOW),
          ('GARANTIAS EXPIRADAS',data['garantias'],GREEN),('TOTAL DE OCORRÊNCIAS',sum(a['ocorrencias'] or 0 for a in alerts),BLUE)]
    for i,(label,val,col) in enumerate(kpis):
        x=25+i*477;box(x,209,440,111)
        d.rounded_rectangle((x+1,210,x+8,319),radius=3,fill=col)
        txt(x+25,225,label,17,MUTED,True);txt(x+25,253,val if val is not None else 'N/D',42,WHITE,True)
    box(25,336,1040,255);box(1080,336,815,255)
    txt(48,352,'OCORRÊNCIAS POR ALERTA',22,WHITE,True)
    txt(1104,352,'SEVERIDADE NA FONTE',22,WHITE,True)
    shown=alerts[:5];maxv=max([a['ocorrencias'] or 0 for a in shown] or [1]) or 1
    for i,a in enumerate(shown):
        y=393+i*39
        txt(48,y,trim(a['codigo'],218,17),17)
        d.rounded_rectangle((285,y+3,925,y+24),radius=5,fill='#2B3A43')
        w=round(640*(a['ocorrencias'] or 0)/maxv)
        if w:d.rounded_rectangle((285,y+3,285+w,y+24),radius=5,fill=YELLOW if i%2==0 else BLUE)
        txt(947,y,a['ocorrencias'] if a['ocorrencias'] is not None else 'N/D',18,WHITE,True)
        txt(1105,y,trim(a['codigo'],390,17),17,WHITE,True)
        txt(1550,y,a['severidade'],18,BLUE if a['severidade']=='Informação' else YELLOW,True)
    if len(alerts)>5:txt(48,566,f'+ {len(alerts)-5} alertas detalhados abaixo',15,MUTED)
    txt(1105,566,'Classificação original do Service Center',15,MUTED)
    txt(25,606,'DETALHAMENTO DE TODOS OS ALERTAS',23,WHITE,True)
    for i,a in enumerate(alerts):
        x=25+(i%2)*952;y=646+(i//2)*242
        box(x,y,918,226)
        txt(x+22,y+15,trim(a['codigo'],660,22,True),22,WHITE,True)
        txt(x+685,y+18,trim(a['severidade'],205,17,True),17,BLUE if a['severidade']=='Informação' else YELLOW,True)
        txt(x+22,y+47,a['tipo'],15,MUTED,True)
        for j,line in enumerate(wrap(a['descricao'],860,18,4)):
            txt(x+22,y+75+j*24,line,18)
        d.line((x+22,y+177,x+896,y+177),fill=LINE,width=2)
        txt(x+22,y+185,f"OCORRÊNCIAS: {a['ocorrencias'] if a['ocorrencias'] is not None else 'N/D'}",16,MUTED,True)
        txt(x+280,y+185,'HORÍMETRO: '+fmt_h(a['horimetro']),16,MUTED)
        txt(x+22,y+204,'ÚLTIMA: '+a['ultima'],15,MUTED,w=865)
    if not alerts:txt(45,694,'Nenhum alerta reconhecido. Confira o PDF.',22,YELLOW)
    footer=646+rows*242
    box(25,footer,1870,70)
    status=data['status'];stats=[('Abertos',status['aberto']),('Em andamento',status['andamento']),('Adiados / dispensados',status['adiado']),('Concluídos',status['concluido'])]
    for i,(label,value) in enumerate(stats):
        x=48+i*458
        txt(x,footer+22,label+':',18,MUTED)
        txt(x+300,footer+20,value if value is not None else 'N/D',21,GREEN if i==1 else WHITE,True)
    txt(28,footer+82,'Fonte: PDF do Service Center. Os alertas são exibidos independentemente de seu status.',15,MUTED)
    txt(28,footer+107,'Observação: '+trim(notes,1650,15) if notes.strip() else 'Dados extraídos do PDF. Classificação da fonte não equivale a ranking de criticidade.',15,YELLOW if notes.strip() else MUTED)
    out=io.BytesIO();im.save(out,format='PNG',optimize=True);return out.getvalue()

def main():
    st.set_page_config(page_title='Monitoramento de alertas',layout='wide')
    st.title('Monitoramento de alertas | Imagem única')
    uploaded=st.file_uploader('Selecione o PDF do Service Center',type=['pdf'])
    if not uploaded:return
    try:data=read_pdf(uploaded.getvalue())
    except Exception as e:st.error(f'Erro ao ler o PDF: {e}');return
    c1,c2,c3=st.columns(3)
    data['cliente']=c1.text_input('Cliente',data['cliente'])
    data['modelo']=c2.text_input('Modelo',data['modelo'])
    data['chassi']=c3.text_input('Chassi',data['chassi'])
    st.info(f"Extraídos: {len(data['alertas'])} alertas ({sum(a['tipo']=='DTC' for a in data['alertas'])} DTCs e {sum(a['tipo']=='Expert Alert' for a in data['alertas'])} Expert Alerts). Confira os registros abaixo.")
    alerts=[]
    for i,original in enumerate(data['alertas']):
        a=original.copy()
        with st.expander(f"{a['codigo']} | {a['tipo']} | {a['ocorrencias']} ocorrências"):
            a['descricao']=st.text_area('Descrição',a['descricao'],key=f'desc_{i}')
            a['severidade']=st.text_input('Severidade da fonte',a['severidade'],key=f'sev_{i}')
            a['ultima']=st.text_input('Última ocorrência',a['ultima'],key=f'last_{i}')
        alerts.append(a)
    notes=st.text_input('Observação opcional','')
    img=dashboard(data,alerts,notes)
    st.image(img,caption='Imagem completa, com todos os alertas extraídos',use_container_width=True)
    st.download_button('Baixar dashboard PNG',img,file_name=f"Monitoramento_{re.sub(r'[^A-Za-z0-9_-]','_',data['chassi'])}.png",mime='image/png',type='primary')
if __name__=='__main__':main()
