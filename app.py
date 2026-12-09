"""Relatorio de alertas Service Center: uma unica imagem PNG.
Instalar: pip install streamlit PyMuPDF Pillow
"""
import io
import re
from pathlib import Path
import fitz
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

GREEN='#188038'; DARK='#173D2A'; TEXT='#21362D'; MUTED='#63766E'; LIGHT='#F3F6F5'; GREY='#E4EBE8'; GOLD='#F2C230'
SEVERITY={'informação':('#1785C1','Informação'),'serviço':('#E6A900','Serviço'),'parada':('#D83A3A','Parada'),'crítico':('#D83A3A','Crítico'),'atenção':('#E6A900','Atenção')}
FONTS=[('C:/Windows/Fonts/arial.ttf','C:/Windows/Fonts/arialbd.ttf'),('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')]
def font(size,bold=False):
    for regular,heavy in FONTS:
        path=heavy if bold else regular
        if Path(path).is_file():return ImageFont.truetype(path,size)
    try:return ImageFont.truetype('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf',size)
    except OSError:return ImageFont.load_default(size=size)

def color_for(s):return SEVERITY.get(str(s).strip().lower(),('#71818A',str(s)))[0]
def split_guidance(s):
    s=re.sub(r'\s+',' ',s or '').strip()
    if ' - ' not in s:return s,[]
    name,guide=s.split(' - ',1)
    return name.strip(),[guide.strip()] if guide.strip() else []

def read_pdf(blob):
    pdf=fitz.open(stream=blob,filetype='pdf');pages=[p.get_text(sort=True) for p in pdf];raw='\n'.join(pages)
    date=re.search(r'\d{2}/\d{2}/\d{4},\s*\d{2}:\d{2}',raw)
    chassis=re.search(r'\b1[A-Z0-9]{16}\b',raw)
    model=re.search(r'\b(20\d{2})\s+JOHN DEERE\s+([^\n]+)',raw)
    if not model:model=re.search(r'\b(?:EMCRT\s+)(20\d{2})\s+JOHN DEERE\s+([^\n]+)',raw)
    customer=re.search(r'(?m)^\s*([A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][A-ZÁÀÂÃÉÊÍÓÔÕÚÇ ]{5,})\s*\n\s*[^\n]+\n\s*[^\n]*\bRS\b',raw)
    status={}
    for label,key in [('Aberto','Aberto'),('Em andamento','Em andamento'),('Adiado e Dispensado','Adiado / dispensado'),('Concluído','Concluído')]:
        m=re.search(re.escape(label)+r'\s*\((\d+)\)',raw);status[key]=int(m.group(1)) if m else None
    totals=re.search(r'Alertas\s+(\d+)\s+DTCs?\s+(\d+)\s+Expert Alerts?',raw)
    if not totals:
        m=re.search(r'Alertas\s+Em andamento\s+(\d+)\s+DTCs?',raw)
        declared_dtc=int(m.group(1)) if m else None;declared_expert=None
    else:declared_dtc=int(totals.group(1));declared_expert=int(totals.group(2))
    ticket=re.search(r'Tíquetes\s+(\d+)\s+Em andamento',raw)
    # Unir paginas, removendo somente cabecalhos e rodapes repetidos.
    clean=[]
    for page in pages:
        page=re.sub(r'(?m)^\s*\d{2}/\d{2}/\d{4},\s*\d{2}:\d{2}\s+1[A-Z0-9]{16}\s*$','',page)
        page=re.sub(r'(?m)^\s*https?://servicecenter\.deere\.com/equipment/[^\n]+','',page)
        page=re.sub(r'(?m)^\s*Copyright ©[^\n]*','',page)
        clean.append(page)
    body='\n'.join(clean).split('Alertas',1)[-1]
    body=re.split(r'PMPs\s*-\s*Programas',body)[0]
    labels='Informação|Serviço|Parada|Crítico|Atenção'
    code=rf'(?m)^[ \t]*([A-Z]{{2,4}}\d?[ \t]+\d{{6}}[.,]\d{{2}})[ \t]+({labels})[ \t]*$'
    expert=rf'(?m)^\s*(O Monitor 4600 Apresenta Baixo Desempenho em Algumas)\s*\n\s*(Condições)\s*\n\s*({labels})\s*$'
    matches=[]
    for m in re.finditer(code,body):matches.append((m.start(),m.end(),m.group(1).replace(',','.').strip(),m.group(2),'DTC'))
    for m in re.finditer(expert,body):matches.append((m.start(),m.end(),m.group(1)+' '+m.group(2),m.group(3),'Expert Alert'))
    matches.sort();alerts=[]
    for i,(start,end,code_value,sev,kind) in enumerate(matches):
        block=body[end:matches[i+1][0] if i+1<len(matches) else len(body)]
        if kind=='DTC':
            desc=re.sub(r'\s+',' ',block.split('Total de ocorrências')[0]).strip()
            desc=re.sub(r'^[A-Z]{2,4}\d?\s+\d{6}[.,]\d{2}\s*','',desc)
            m=re.search(r'Total de ocorrências\s+Última ocorrência\s*(\d+)\s+(\d{1,2} de [^\n|]+?BRT)\s*\|\s*(\d+[.,]\d+)',block)
        else:
            desc=code_value
            m=re.search(r'Categoria\s+Total de ocorrências\s+Expert Alert\s*[–-]\s*Tempo de operação\s+(\d+)\s+Última ocorrência\s+Solução\s+(\d{1,2} de [^\n|]+?BRT)\s*\|\s*(\d+[.,]\d+)',block)
        alerts.append({'codigo':code_value,'tipo':kind,'severidade':sev,'descricao':desc,
                       'ocorrencias':int(m.group(1)) if m else None,
                       'ultima':m.group(2).strip() if m else 'Não identificada',
                       'horimetro':float(m.group(3).replace(',','.')) if m else None})
    return {'cliente':customer.group(1).strip() if customer else 'Não identificado',
            'chassi':chassis.group() if chassis else 'Não identificado',
            'modelo':model.group(2).strip() if model else 'Não identificado','ano':model.group(1) if model else '',
            'registro':date.group() if date else 'Não identificado','status':status,
            'tickets':int(ticket.group(1)) if ticket else None,'dtc_declarados':declared_dtc,
            'expert_declarados':declared_expert,'alertas':alerts,'paginas':len(pdf)}

def hours(v):return f'{v:,.2f}'.replace(',','X').replace('.',',').replace('X','.')+' h' if v is not None else 'N/D'

def make_png(data,alerts,actions):
    W=1600;draw_probe=ImageDraw.Draw(Image.new('RGB',(1,1)))
    def wrap(value,width,size=16,bold=False):
        words=str(value).split();out=[];line='';ft=font(size,bold)
        for word in words:
            attempt=(line+' '+word).strip()
            if draw_probe.textbbox((0,0),attempt,font=ft)[2]<=width:line=attempt
            else:
                if line:out.append(line)
                line=word
        if line:out.append(line)
        return out or ['']
    n=len(alerts);chart_h=max(280,105+n*44)
    # Linhas variaveis tanto para descricoes quanto para orientacoes.
    row_lines=[wrap(split_guidance(a['descricao'])[0],665,15) for a in alerts]
    row_heights=[max(57,len(lines)*23+17) for lines in row_lines]
    table_h=90+sum(row_heights) if alerts else 147
    action_lines=[(code,wrap(guide,1160,16)) for code,guide in actions]
    action_heights=[max(51,len(lines)*24+20,len(wrap(code,235,14,True))*19+18) for code,lines in action_lines]
    action_h=max(100,65+sum(action_heights))
    y0=247+chart_h+16; action_y=y0+table_h+16;H=action_y+action_h+56
    im=Image.new('RGB',(W,H),'white');d=ImageDraw.Draw(im)
    def text(x,y,value,size=18,col=TEXT,bold=False):d.text((x,y),str(value),font=font(size,bold),fill=col)
    def box(x,y,w,h,fill='white',radius=9):d.rounded_rectangle((x,y,x+w,y+h),radius=radius,fill=fill,outline=GREY,width=2)
    d.rectangle((0,0,W,110),fill=DARK);d.rectangle((0,0,9,110),fill=GOLD)
    text(35,15,'MONITORAMENTO DE ALERTAS',35,'white',True)
    text(37,61,f"JOHN DEERE {data['modelo']}  |  Ano {data['ano']}",18,'#D8E8DF')
    text(37,87,f"Cliente: {data['cliente']}  |  Chassi: {data['chassi']}",16,'#D8E8DF')
    text(1240,28,'REGISTRO DO RELATÓRIO',15,'#D8E8DF',True);text(1240,56,data['registro'],18,'white')
    d.polygon([(1555,0),(1600,0),(1600,110),(1510,110)],fill=GOLD)
    latest=max((a['horimetro'] for a in alerts if a['horimetro'] is not None),default=None)
    kpis=[('DTCs NO DOCUMENTO',data['dtc_declarados'] if data['dtc_declarados'] is not None else sum(a['tipo']=='DTC' for a in alerts)),
          ('OCORRÊNCIAS REGISTRADAS',sum(a['ocorrencias'] or 0 for a in alerts)),
          ('TÍQUETES EM ANDAMENTO',data['tickets'] if data['tickets'] is not None else 'N/D'),
          ('MAIOR HORÍMETRO REGISTRADO',hours(latest))]
    for i,(label,val) in enumerate(kpis):
        x=24+i*396;box(x,129,373,101,LIGHT);d.rectangle((x,137,x+6,223),fill=GREEN if i<2 else GOLD)
        text(x+20,147,label,15,MUTED,True);text(x+20,177,val,29,DARK,True)
    box(24,247,960,chart_h);box(1000,247,576,chart_h)
    text(45,263,'OCORRÊNCIAS POR CÓDIGO',21,DARK,True)
    maxcount=max([a['ocorrencias'] or 0 for a in alerts] or [1]) or 1
    for i,a in enumerate(alerts):
        y=305+i*44;label='Expert Alert '+str(i+1) if a['tipo']=='Expert Alert' else a['codigo']
        text(45,y,label,15)
        d.rounded_rectangle((305,y+4,891,y+25),radius=4,fill=GREY)
        width=round(586*(a['ocorrencias'] or 0)/maxcount)
        if width:d.rounded_rectangle((305,y+4,305+width,y+25),radius=4,fill=color_for(a['severidade']))
        text(907,y,a['ocorrencias'] if a['ocorrencias'] is not None else 'N/D',17,DARK,True)
    text(1021,263,'STATUS DOS ALERTAS',21,DARK,True)
    for i,(label,val) in enumerate(data['status'].items()):
        y=307+i*47;box(1022,y,532,39,LIGHT,4);text(1040,y+8,label,17);text(1504,y+8,val if val is not None else 'N/D',19,DARK,True)
    text(1022,chart_h+199,'GRAVIDADE / SEVERIDADE',15,DARK,True)
    for j,(label,col) in enumerate([('Informação','#1785C1'),('Serviço','#E6A900'),('Parada','#D83A3A')]):
        x=1022+j*173;d.ellipse((x,chart_h+227,x+15,chart_h+242),fill=col);text(x+22,chart_h+223,label,14)
    box(24,y0,1552,table_h);text(44,y0+14,'DETALHAMENTO DE TODOS OS ALERTAS',21,DARK,True)
    d.rectangle((42,y0+53,1558,y0+88),fill=GREY)
    for x,label in [(53,'Código'),(343,'Descrição completa'),(1048,'Gravidade'),(1190,'Ocorr.'),(1268,'Última ocorrência'),(1450,'Horímetro')]:text(x,y0+62,label,14,DARK,True)
    y=y0+91
    for i,a in enumerate(alerts):
        height=row_heights[i]
        if i%2==0:d.rectangle((42,y,1558,y+height-2),fill='#F8FAF9')
        text(53,y+11,'Expert Alert' if a['tipo']=='Expert Alert' else a['codigo'],15,DARK,True)
        for j,line in enumerate(row_lines[i]):text(343,y+9+j*23,line,15)
        text(1048,y+11,a['severidade'],15,color_for(a['severidade']),True)
        text(1190,y+11,a['ocorrencias'] if a['ocorrencias'] is not None else 'N/D',16,DARK,True)
        for j,line in enumerate(wrap(a['ultima'],172,12)[:3]):text(1268,y+8+j*17,line,12)
        text(1450,y+11,hours(a['horimetro']),13)
        y+=height
    box(24,action_y,1552,action_h,LIGHT)
    text(44,action_y+13,'ORIENTAÇÕES PRESENTES NOS ALERTAS',21,DARK,True)
    y=action_y+54
    if not action_lines:text(46,y,'Nenhuma orientação após o traço foi identificada no documento.',17)
    for (code,lines),height in zip(action_lines,action_heights):
        d.rectangle((44,y-1,50,y+height-12),fill=GREEN)
        # Codigo ou titulo com quebra de linha, sem truncar.
        for j,line in enumerate(wrap(code,235,14,True)):
            text(66,y+j*19,line,14,DARK,True)
        for j,line in enumerate(lines):text(329,y+j*24,line,16)
        y+=height
    text(27,H-28,'Fonte: PDF Service Center. Cores representam a severidade informada na fonte, não uma classificação calculada.',13,MUTED)
    out=io.BytesIO();im.save(out,format='PNG');return out.getvalue()

def main():
    st.set_page_config(page_title='Monitoramento de alertas',layout='wide')
    st.title('Monitoramento de alertas | Imagem única')
    upload=st.file_uploader('PDF do Service Center',type=['pdf'])
    if not upload:return
    try:data=read_pdf(upload.getvalue())
    except Exception as e:st.error(f'Falha na leitura do PDF: {e}');return
    c1,c2,c3=st.columns(3)
    data['cliente']=c1.text_input('Cliente',data['cliente']);data['modelo']=c2.text_input('Modelo',data['modelo']);data['chassi']=c3.text_input('Chassi',data['chassi'])
    alerts=[]
    options=['Informação','Serviço','Parada','Crítico','Atenção']
    for i,original in enumerate(data['alertas']):
        a=original.copy()
        with st.expander(f"{a['codigo']} | {a['severidade']} | {a['ocorrencias']} ocorrências"):
            a['descricao']=st.text_area('Texto original: nome - orientações',a['descricao'],key=f'd{i}')
            c1,c2,c3,c4=st.columns(4)
            idx=options.index(a['severidade']) if a['severidade'] in options else 0
            a['severidade']=c1.selectbox('Gravidade na fonte',options,index=idx,key=f's{i}')
            a['ocorrencias']=c2.number_input('Ocorrências',min_value=0,value=a['ocorrencias'] or 0,key=f'n{i}')
            a['ultima']=c3.text_input('Última ocorrência',a['ultima'],key=f'u{i}')
            a['horimetro']=c4.number_input('Horímetro',min_value=0.0,value=float(a['horimetro'] or 0),key=f'h{i}')
        alerts.append(a)
    dtc=sum(a['tipo']=='DTC' for a in alerts);expert=sum(a['tipo']=='Expert Alert' for a in alerts)
    st.write(f'**Extraídos:** {dtc} DTCs, {expert} Expert Alerts e {sum(a["ocorrencias"] or 0 for a in alerts)} ocorrências.')
    if data['dtc_declarados'] is not None and dtc!=data['dtc_declarados']:
        st.error(f"Divergência: PDF informa {data['dtc_declarados']} DTCs, mas foram extraídos {dtc}. Revise antes do envio.")
    actions=[]
    st.subheader('Orientações identificadas após o traço')
    for i,a in enumerate(alerts):
        _,guides=split_guidance(a['descricao'])
        for j,guide in enumerate(guides):
            updated=st.text_area(f"{a['codigo']} | Orientação",guide,key=f'action{i}_{j}')
            if updated.strip():actions.append((a['codigo'],updated.strip()))
    png=make_png(data,alerts,actions)
    st.image(png,caption='Imagem completa',use_container_width=True)
    st.download_button('Baixar relatório PNG',png,file_name=f"Monitoramento_{re.sub('[^A-Za-z0-9]','_',data['chassi'])}.png",mime='image/png',type='primary')
if __name__=='__main__':main()
