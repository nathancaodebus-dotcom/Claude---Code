"""Vérification indépendante (phase 0) des chiffres de calibration de la section 7.5. 100 000 simulations, 200 trades.
Modèle : gain +1,8 R, perte -1 R, coût 0,1 R, risque 0,5 % du capital courant, niveau 2a actif (risque / 2 à 8 % de DD),
arrêt des entrées à 12 % (2b), niveau 3 tous les 25 trades dès 50. Résultat obtenu le 2026-12-15 :
  p=0.45 : 2a=25.9 %  2b=1.0 %  niveau3=1.9 %  2b ou 3=2.2 %
  p=0.36 : 2a=91.1 %  2b=48.2 % niveau3=60.7 % 2b ou 3=62.9 %
"""
import numpy as np
def sim(p, n_sims=100_000, n=200, seed=1):
    rng=np.random.default_rng(seed)
    win=rng.random((n_sims,n))<p
    r=np.where(win,1.8-0.1,-1.0-0.1)
    eq=np.ones(n_sims); peak=np.ones(n_sims); f=np.full(n_sims,0.005)
    hit2a=np.zeros(n_sims,bool); hit2b=np.zeros(n_sims,bool); hit3=np.zeros(n_sims,bool)
    ref=0.45*1.7-0.55*1.1; sd=np.sqrt(0.45*0.55)*2.8
    cs=np.cumsum(r,axis=1)
    for t in range(n):
        risk=np.where((1-eq/peak)>=0.08,f/2,f)
        alive=~hit2b
        eq=np.where(alive,eq*(1+risk*r[:,t]),eq)
        peak=np.maximum(peak,eq)
        dd=1-eq/peak
        hit2a|=dd>=0.08; hit2b|=dd>=0.12
        k=t+1
        if k>=50 and (k-50)%25==0:
            hit3|=(cs[:,t]/k)<ref-2.5*sd/np.sqrt(k)
    print(f"p={p}: 2a={hit2a.mean():.1%} 2b={hit2b.mean():.1%} n3={hit3.mean():.1%} un_des_deux(2b|3)={(hit2b|hit3).mean():.1%}")
sim(0.45); sim(0.36)
