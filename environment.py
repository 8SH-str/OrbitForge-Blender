"""Bounded RGBE reader for the equirectangular Radiance files in the local library."""
from functools import lru_cache
import re
import numpy as np
from PIL import Image


def read(path):
    with path.open("rb") as f:
        def take(n):
            buf=f.read(n)
            if len(buf)!=n:
                raise ValueError("环境图不完整")
            return buf
        for _ in range(100):
            line=f.readline(4096).strip()
            if not line:
                break
        match=re.fullmatch(rb"-Y (\d+) \+X (\d+)",f.readline(120).strip())
        if not match:
            raise ValueError("仅支持标准 Radiance 全景图")
        h,w=map(int,match.groups())
        if not (1<=h<=2048 and 8<=w<=4096):
            raise ValueError("环境图尺寸超出范围")
        data=np.empty((h,4,w),dtype="u1")
        for row in data:
            if take(4)!=b"\x02\x02"+w.to_bytes(2,"big"):
                raise ValueError("环境图编码不受支持")
            for channel in row:
                j=0
                while j<w:
                    code=take(1)[0]
                    n=code-128 if code>128 else code
                    if not n or j+n>w:
                        raise ValueError("环境图数据损坏")
                    channel[j:j+n]=take(1)[0] if code>128 else np.frombuffer(take(n),dtype="u1")
                    j+=n
    rgb=data[:,:3,:].transpose(0,2,1).astype("f4")
    return np.ldexp(rgb,data[:,3,:,None].astype("i4")-136)


@lru_cache(maxsize=8)
def thumbnail(path,modified):
    rgb=read(path)
    return Image.fromarray((np.power(rgb/(rgb+1),1/2.2)*255).astype("u1")).resize((156,78))
