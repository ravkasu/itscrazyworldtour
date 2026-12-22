import numpy as np, subprocess, sys
SR=44100
def pluck(f, dur, bright=1.0):
    t=np.arange(int(SR*dur))/SR
    sig=np.zeros_like(t)
    for h in range(1,14):
        # jawari buzz: strong mid harmonics with slow beating
        amp=(1/h)**0.7*(1+0.6*np.sin(2*np.pi*0.7*t*h/3+h))
        sig+=amp*np.sin(2*np.pi*f*h*t*(1+0.0004*h))*np.exp(-t*(0.25+0.05*h)/bright)
    return sig*np.minimum(1,t/0.01)
def bell(f, dur):
    t=np.arange(int(SR*dur))/SR
    parts=[(1,1),(2.76,.5),(5.4,.3),(8.93,.15),(1.003,.8)]
    return sum(a*np.sin(2*np.pi*f*r*t)*np.exp(-t*(1.2+r*0.6)) for r,a in parts)*np.minimum(1,t/0.003)
def track(sa, length, seed, bpm_cycle=4.0):
    rng=np.random.default_rng(seed)
    out=np.zeros(int(SR*(length+6)))
    pa=sa*1.5/2; lowsa=sa/2
    seq=[pa,sa,sa,lowsa]
    step=bpm_cycle/4
    t=0.0
    while t<length:
        for i,f in enumerate(seq):
            s=int(SR*(t+i*step)); p=pluck(f,5.5)
            out[s:s+len(p)]+=0.35*p
        t+=bpm_cycle
    # soft pad (Sa+Pa+Sa') slow swell
    tt=np.arange(len(out))/SR
    pad=sum(np.sin(2*np.pi*f*tt+rng.random()*6) for f in [sa, sa*1.5, sa*2, sa*1.0035])
    out+=0.05*pad*(0.6+0.4*np.sin(2*np.pi*tt/9))
    # temple bells
    for bt in np.arange(rng.uniform(0.5,2),length,rng.uniform(5,8)):
        s=int(SR*bt); b=bell(sa*4*rng.choice([1,1.5,2]),4)
        out[s:s+len(b)]+=0.22*b
    out=out[:int(SR*length)]
    fade=int(SR*1.5); out[:int(SR*0.5)]*=np.linspace(0,1,int(SR*0.5)); out[-fade:]*=np.linspace(1,0,fade)
    out/=np.abs(out).max()*1.12
    st=np.stack([out, np.roll(out,int(SR*0.012))],1)
    return (st*32767).astype(np.int16)
for name,sa,seed,cyc in [("devotional-drone-c-sharp",138.59,1,4.0),("devotional-drone-d",146.83,2,3.6),("devotional-drone-a",110.0,3,4.4)]:
    pcm=track(sa,60,seed,cyc)
    p=subprocess.run(["ffmpeg","-y","-v","error","-f","s16le","-ar",str(SR),"-ac","2","-i","-",
        "-af","aecho=0.8:0.7:60|180:0.25|0.15,loudnorm=I=-16:TP=-1.5","-c:a","libmp3lame","-b:a","192k",
        f"{sys.argv[1]}/{name}.mp3"],input=pcm.tobytes())
    print(name, p.returncode)
