"""Mesin keputusan FDSS KIP Kuliah - aturan dinamis, fuzzy Mamdani dan centroid."""
from __future__ import annotations
import json, re
from pathlib import Path
import numpy as np
import pandas as pd

def load_rules(path='rules_config.json'):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def clean_data(df):
    out=df.copy(); missing_before=int(out.isna().sum().sum())
    out.columns=[str(c).strip() for c in out.columns]
    for c in out.select_dtypes(include=['object']).columns:
        out[c]=out[c].fillna('Tidak Diketahui').astype(str).str.replace(r'\s+',' ',regex=True).str.strip()
    for c in out.select_dtypes(include=[np.number]).columns:
        out[c]=out[c].replace([np.inf,-np.inf],np.nan).fillna(out[c].median() if out[c].notna().any() else 0)
    out=out.replace({'Provensi':'Tingkat Provinsi','provensi':'Tingkat Provinsi','0 M2 ':'Tidak Memiliki Tanah (0 M2)'})
    return out, {'missing_cells_before':missing_before,'rows_preserved':len(out)}

def dynamic_dimension_bounds(cfg):
    bk,bu=cfg['bobot_khusus'],cfg['bobot_prioritas_umum']; iw=cfg.get('bobot_individual',{})
    pmax=max(map(float,bu.values())); dmax=max(map(float,bk['desil'].values()))
    distmax=float(cfg.get('jarak_pusat_kota',{}).get('prioritas',{}).get('P1',{}).get('poin',30))
    admin=float(bk['aktif_dtsen'])*iw.get('Aktif DTSEN',1)+dmax*iw.get('Desil DTSEN',1)+float(bk['no_kip'])*iw.get('No. KIP',1)+float(bk['no_kks'])*iw.get('No. KKS',1)
    economy=2*pmax*iw.get('Pekerjaan Ortu',1)+2*pmax*iw.get('Penghasilan Ortu',1)
    home=sum(pmax*iw.get(k,1) for k in ['Kepemilikan Rumah','Sumber Listrik','Luas Tanah','Luas Bangunan','Sumber Air','MCK'])
    other=pmax*iw.get('Prestasi Siswa',1)+pmax*iw.get('Jumlah Tanggungan',1)+distmax*iw.get('Jarak Pusat Kota (KM)',1)
    return {'administrasi':admin,'ekonomi':economy,'hunian':home,'tanggungan_prestasi_jarak':other}

def dynamic_score_bounds(cfg):
    bounds=dynamic_dimension_bounds(cfg)
    return 0.0,float(sum(bounds.values()))

def _contains(v, words):
    t=str(v).lower().strip(); return any(w in t for w in words)
def _p(cfg,key): return float(cfg['bobot_prioritas_umum'][key])
def _jarak_points(v,cfg):
    try: x=float(v)
    except: x=0
    if x>30:return float(cfg['jarak_pusat_kota']['prioritas']['P1']['poin'])
    if 21<=x<=30:return float(cfg['jarak_pusat_kota']['prioritas']['P2']['poin'])
    if 11<=x<=20:return float(cfg['jarak_pusat_kota']['prioritas']['P3']['poin'])
    if 5<=x<11:return float(cfg['jarak_pusat_kota']['prioritas']['P4']['poin'])
    return float(cfg['jarak_pusat_kota']['prioritas']['P5']['poin'])

def _trap(x,a,b,c,d):
    arr=np.asarray(x,dtype=float)
    if b==a: left=np.where(arr>=b,1.0,0.0)
    else: left=np.clip((arr-a)/(b-a),0.0,1.0)
    if d==c: right=np.where(arr<=c,1.0,0.0)
    else: right=np.clip((d-arr)/(d-c),0.0,1.0)
    y=np.minimum(left,right)
    y=np.where((arr>=b)&(arr<=c),1.0,y)
    y=np.where((arr<a)|(arr>d),0.0,y)
    if b==a: y=np.where(arr==a,1.0,y)
    if d==c: y=np.where(arr==d,1.0,y)
    return float(y) if y.ndim==0 else y

def _tri(x,a,b,c):
    arr=np.asarray(x,dtype=float)
    left=np.zeros_like(arr) if b==a else np.clip((arr-a)/(b-a),0.0,1.0)
    right=np.zeros_like(arr) if c==b else np.clip((c-arr)/(c-b),0.0,1.0)
    y=np.minimum(left,right)
    y=np.where(arr==b,1.0,y)
    y=np.where((arr<=a)|(arr>=c),0.0,y)
    return float(y) if y.ndim==0 else y

def _centroid_fuzzy(dimensions):
    # Four fuzzy dimensions, Mamdani-style aggregation to linguistic output sets.
    x=np.linspace(0,1,1001)
    # Average normalized dimensions weighted equally; overlapping triangular/trapezoidal memberships.
    z=float(np.mean(dimensions))
    low=_trap(z,0,0,0.28,0.48)
    mid=_tri(z,0.30,0.50,0.70)
    high=_tri(z,0.52,0.75,0.94)
    very=_trap(z,0.78,0.92,1,1)
    out=np.maximum.reduce([np.minimum(low,_trap(x,0,0,0.25,0.48)),np.minimum(mid,_tri(x,0.25,0.50,0.75)),np.minimum(high,_tri(x,0.50,0.76,1.0)),np.minimum(very,_trap(x,0.75,0.90,1,1))])
    return float(np.trapezoid(x*out,x)/np.trapezoid(out,x)) if np.trapezoid(out,x)>0 else 0.0

def evaluate_row(row,cfg):
    bk,bu=cfg['bobot_khusus'],cfg['bobot_prioritas_umum']; d={}; veto=False; reasons=[]
    active=str(row.get('Aktif DTSEN','')).lower(); d['Aktif DTSEN']=float(bk['aktif_dtsen']) if 'aktif' in active and 'tidak' not in active else 0
    m=re.search(r'\d+',str(row.get('Desil DTSEN',''))); desil=int(m.group()) if m else 0
    d['Desil DTSEN']=float(bk['desil'].get(str(desil),0))
    if desil>=5: veto=True; reasons.append(f'Desil {desil} (gugur administratif)')
    for col,key in [('No. KIP','no_kip'),('No. KKS','no_kks')]:
        v=str(row.get(col,'')).strip().lower(); d[col]=float(bk[key]) if v not in ['','-','0','nan','none','tidak diketahui','tidak ada'] else 0
    def job(v,is_mom=False):
        t=str(v).lower()
        if _contains(t,['belum','tidak bekerja']) or (is_mom and 'ibu rumah tangga' in t):return _p(cfg,'P1')
        if _contains(t,['buruh','harian lepas','pembantu']):return _p(cfg,'P2')
        if _contains(t,['tukang','mekanik','sopir','penata','seniman']):return _p(cfg,'P3')
        if _contains(t,['pedagang','petani','pekebun','peternak','nelayan']):return _p(cfg,'P4')
        if _contains(t,['guru','perawat','bidan','karyawan','swasta','honorer','pensiunan']):return _p(cfg,'P5')
        return _p(cfg,'P6')
    d['Pekerjaan Ortu']=job(row.get('Pekerjaan Ayah',''))+job(row.get('Pekerjaan Ibu',''),True)
    def income(v):
        t=str(v).lower()
        if 'tidak berpenghasilan' in t:return _p(cfg,'P1')
        if '<' in t or 'kurang' in t:return _p(cfg,'P2')
        if '1.000.000' in t and '2.500.000' in t:return _p(cfg,'P3')
        if '2.500.001' in t:return _p(cfg,'P4')
        return _p(cfg,'P5')
    d['Penghasilan Ortu']=income(row.get('Penghasilan Ayah',''))+income(row.get('Penghasilan Ibu',''))
    rumah=str(row.get('Kepemilikan Rumah','')).lower(); d['Kepemilikan Rumah']=_p(cfg,'P1') if _contains(rumah,['bebas sewa','menumpang']) else _p(cfg,'P2') if _contains(rumah,['kontrak','sewa']) else _p(cfg,'P3') if 'milik sendiri' in rumah else _p(cfg,'P4')
    listrik=str(row.get('Sumber Listrik','')).lower(); d['Sumber Listrik']=_p(cfg,'P1') if 'tidak ada' in listrik else _p(cfg,'P2') if 'menumpang' in listrik else _p(cfg,'P3') if 'genset' in listrik else _p(cfg,'P4')
    tanah=str(row.get('Luas Tanah','')).lower(); d['Luas Tanah']=_p(cfg,'P1') if 'tidak memiliki' in tanah or '0 m2' in tanah else _p(cfg,'P2') if 'sempit' in tanah or '< 50' in tanah else _p(cfg,'P3') if '50-100' in tanah or 'sederhana' in tanah else _p(cfg,'P4') if '101-200' in tanah else _p(cfg,'P5')
    bang=str(row.get('Luas Bangunan',row.get('Sumber Bangunan',''))).lower(); d['Luas Bangunan']=_p(cfg,'P1') if '< 21' in bang or 'darurat' in bang else _p(cfg,'P2') if '21 - 36' in bang or 'kecil' in bang else _p(cfg,'P3') if '37-60' in bang or 'sederhana' in bang else _p(cfg,'P4') if '61-100' in bang else _p(cfg,'P5')
    air=str(row.get('Sumber Air','')).lower(); d['Sumber Air']=_p(cfg,'P1') if _contains(air,['mata air','sungai','danau','waduk','hujan']) else _p(cfg,'P2') if 'sumur gali' in air else _p(cfg,'P3') if _contains(air,['bor','pompa','isi ulang']) else _p(cfg,'P4')
    mck=str(row.get('MCK','')).lower(); d['MCK']=_p(cfg,'P1') if 'berbagi' in mck else _p(cfg,'P2') if 'diluar' in mck else _p(cfg,'P3')
    prest=str(row.get('Prestasi Siswa','')).lower(); d['Prestasi Siswa']=_p(cfg,'P1') if 'nasional' in prest else _p(cfg,'P2') if 'provinsi' in prest or 'provensi' in prest else _p(cfg,'P3') if 'kabupaten' in prest or 'kota' in prest else _p(cfg,'P4') if 'sekolah' in prest else _p(cfg,'P5')
    tang=str(row.get('Jumlah Tanggungan','')); mt=re.search(r'\d+',tang); nt=int(mt.group()) if mt else 0; d['Jumlah Tanggungan']=_p(cfg,'P1') if nt>=6 else _p(cfg,'P2') if nt==5 else _p(cfg,'P3') if nt==4 else _p(cfg,'P4') if nt==3 else _p(cfg,'P5') if nt==2 else _p(cfg,'P6')
    d['Jarak Pusat Kota (KM)']=_jarak_points(row.get('Jarak Pusat Kota (KM)',0),cfg)
    iw=cfg.get('bobot_individual', {})
    d={k:float(v)*float(iw.get(k,1.0)) for k,v in d.items()}
    total=sum(d.values()); min_score,max_score=dynamic_score_bounds(cfg)
    # Four interpretable dimensions; each denominator follows the current rules/bobot config.
    bounds=dynamic_dimension_bounds(cfg)
    dims=[(d['Aktif DTSEN']+d['Desil DTSEN']+d['No. KIP']+d['No. KKS'])/(bounds['administrasi'] or 1),
          (d['Pekerjaan Ortu']+d['Penghasilan Ortu'])/(bounds['ekonomi'] or 1),
          (d['Kepemilikan Rumah']+d['Sumber Listrik']+d['Luas Tanah']+d['Luas Bangunan']+d['Sumber Air']+d['MCK'])/(bounds['hunian'] or 1),
          (d['Prestasi Siswa']+d['Jumlah Tanggungan']+d['Jarak Pusat Kota (KM)'])/(bounds['tanggungan_prestasi_jarak'] or 1)]
    weights=cfg.get('bobot_kriteria',{}); dims=[float(np.clip(v,0,1))*float(weights.get(k,1)) for v,k in zip(dims,['administrasi','ekonomi','hunian','tanggungan_prestasi_jarak'])]
    den=sum(float(weights.get(k,1)) for k in ['administrasi','ekonomi','hunian','tanggungan_prestasi_jarak']) or 1
    dims=[v/den*4 for v in dims]
    fuzzy=0.0 if veto else _centroid_fuzzy(dims)
    fm=cfg['fuzzy_membership']
    kategori='GUGUR ADMINISTRATIF' if veto else 'SANGAT LAYAK' if fuzzy>=fm['sangat_layak_min'] else 'LAYAK' if fuzzy>=fm['layak_min'] else 'DIPERTIMBANGKAN' if fuzzy>=fm['dipertimbangkan_min'] else 'KURANG LAYAK'
    return {'Skor_Pakar':round(total,2),'Indeks_Fuzzy':round(fuzzy,4),'Kategori_FDSS':kategori,'Kategori_Keputusan':kategori,'Flag_Gugur':veto,'Keterangan_Pakar':'; '.join(reasons) if reasons else 'Memenuhi syarat administratif','Keterangan':'; '.join(reasons) if reasons else 'Memenuhi syarat administratif','Rincian_JSON':json.dumps(d,ensure_ascii=False),'Detail_Poin':d,'_detail':d}

def evaluate_dataframe(df,cfg):
    clean,profile=clean_data(df); rows=[evaluate_row(r,cfg) for _,r in clean.iterrows()]
    result=pd.concat([clean.reset_index(drop=True),pd.DataFrame(rows)],axis=1)
    eligible=result[~result.Flag_Gugur].copy(); eligible['Peringkat']=eligible['Indeks_Fuzzy'].rank(ascending=False,method='min').astype(int)
    eligible=eligible.sort_values(['Peringkat','Skor_Pakar'],ascending=[True,False])
    result['Peringkat']=0; result.loc[eligible.index,'Peringkat']=eligible.Peringkat
    result['Status_Seleksi']=np.where(result.Flag_Gugur,'GUGUR ADMINISTRATIF',result.Kategori_FDSS)
    return result.sort_values(['Flag_Gugur','Peringkat','Skor_Pakar'],ascending=[True,True,False]).reset_index(drop=True),profile

def saw_ranking(df,cfg):
    clean,_=clean_data(df)
    detail_rows=[evaluate_row(r,cfg)['_detail'] for _,r in clean.iterrows()]
    mat=pd.DataFrame(detail_rows).fillna(0.0)
    group_map={
      'administrasi':['Aktif DTSEN','Desil DTSEN','No. KIP','No. KKS'],
      'ekonomi':['Pekerjaan Ortu','Penghasilan Ortu'],
      'hunian':['Kepemilikan Rumah','Sumber Listrik','Luas Tanah','Luas Bangunan','Sumber Air','MCK'],
      'tanggungan_prestasi_jarak':['Prestasi Siswa','Jumlah Tanggungan','Jarak Pusat Kota (KM)']}
    group_w=cfg.get('bobot_kriteria',{}); individual=cfg.get('bobot_individual',{})
    score=pd.Series(0.0,index=mat.index)
    for group,cols in group_map.items():
        gw=float(group_w.get(group,1.0)); per=gw/max(len(cols),1)
        for col in cols:
            denom=float(mat[col].max()) or 1.0
            score += (mat[col]/denom)*per*float(individual.get(col,1.0))
    result=clean.copy(); result['SAW_Score']=score
    result['Flag_Gugur']=[evaluate_row(r,cfg)['Flag_Gugur'] for _,r in clean.iterrows()]
    result=result[~result.Flag_Gugur].copy()
    result['SAW_Rank']=result.SAW_Score.rank(ascending=False,method='min').astype(int)
    return result.sort_values(['SAW_Rank','SAW_Score'],ascending=[True,False])

def sensitivity_analysis(df,cfg):
    from scipy.stats import spearmanr
    scenarios={}
    for name in ['Baseline','Afirmasi Ekonomi Ekstrem','Afirmasi Wilayah Pelosok']:
        c=json.loads(json.dumps(cfg))
        if name=='Afirmasi Ekonomi Ekstrem':
            for k in ['Pekerjaan Ortu','Penghasilan Ortu']: c.setdefault('bobot_individual',{})[k]=1.5
            for k in ['No. KIP','No. KKS']: c.setdefault('bobot_individual',{})[k]=0.7
        elif name=='Afirmasi Wilayah Pelosok': c.setdefault('bobot_individual',{})['Jarak Pusat Kota (KM)']=2.0
        ev,_=evaluate_dataframe(df,c); scenarios[name]=ev[~ev.Flag_Gugur][['No_Pendaftaran','Nama Siswa','Indeks_Fuzzy','Peringkat']].copy()
    base=scenarios['Baseline'].set_index('No_Pendaftaran')['Peringkat']; correlations={}
    for name,tab in scenarios.items():
        other=tab.set_index('No_Pendaftaran')['Peringkat']; common=base.index.intersection(other.index)
        correlations[name]=float(spearmanr(base.loc[common],other.loc[common]).statistic) if len(common)>1 else 1.0
    return scenarios,correlations


# Alias kompatibilitas untuk versi app.py yang lebih lama.
def evaluate_applicant(row, cfg):
    return evaluate_row(row, cfg)
