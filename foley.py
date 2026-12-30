"""Deterministic stereo wind, dirt, suspension and freewheel sound effects."""
import array
import math
import random
import wave


def synth(travel,fps,dest,check=None):
    with wave.open(str(dest),"wb") as audio:
        audio.setparams((2,2,44100,0,"NONE",""))
        _stream(travel,fps,audio,check)


def _stream(travel,fps,audio,check):
    rng = random.Random(294)
    rate = 44100
    n = round(len(travel)*rate/fps)
    samples = array.array("h")
    wind = mid = tick = impact = wide = phase = 0.
    for i in range(n):
        if i%rate==0:
            if check:
                check()
            audio.writeframesraw(samples.tobytes())
            del samples[:]
        j = min(len(travel)-1,int(i*fps/rate))
        _,_,speed,bank,_,bump,braking = travel[j]
        s = speed/10
        noise = rng.uniform(-1,1)
        wind += .016*(noise-wind)
        mid += .19*(noise-mid)
        wide += .085*(rng.uniform(-1,1)-wide)
        phase += speed*16/rate
        if phase>=1:
            tick = .16
            phase -= 1
        tick *= .927
        if rng.random()<.00065*s:
            impact = rng.uniform(.06,.22)
        impact *= .991
        body = mid*(.15+abs(bump)*2+impact)+wind*.94*s
        grit = noise*(tick*.31+impact*.35+.009+min(.014,braking*.005))
        gain = 29400*min(1,i/4200,(n-i)/6600)*s
        for side in [-1,1]:
            x = gain*((body+grit)*(1+bank*side*.38)+wide*.096*side)
            samples.append(round(31000*math.tanh(x/31000)))
    audio.writeframesraw(samples.tobytes())
