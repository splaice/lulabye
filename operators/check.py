"""Direct kernel checks independent of the ONNX runtime."""
import ctypes as c
import numpy as np
from pathlib import Path
lib=c.CDLL(str(Path('.build/operators.so').resolve()))
def call(name,*args):
    flat=[]
    for x in args:
        if isinstance(x,np.ndarray):
            assert x.dtype==np.float32 and x.flags.c_contiguous
            flat.extend([c.c_void_p(x.ctypes.data),c.c_size_t(x.size)])
        else:
            flat.append(c.c_float(x) if isinstance(x,float) else c.c_uint64(x))
    result=getattr(lib,'lb_'+name)(*flat)
    assert lib.blood_last_trap_code()==0
    return result

def check(out,ref):
    np.testing.assert_allclose(out,ref,rtol=1e-5,atol=1e-5,equal_nan=False)

if __name__=='__main__':
    rng=np.random.default_rng(25)
    def rand(*dims):return rng.standard_normal(dims,dtype=np.float32)
    for n in [1,44,176,200,704,1025]:
        a=rand(n)*100
        r=np.exp(a.astype(float)-a.max())
        assert call('softmax',a)
        check(a,r/r.sum())
        a=rand(n)*40
        r=a/(1+np.exp(-a.astype(float)))
        assert call('activate',a)
        check(a,r)
        b=rand(n)
        r=a+.5*b
        assert call('residual',a,b,.5)
        check(a,r)
    for n in [1,15,16,200]:
        a,b,w=rand(n,176),rand(176),rand(176,31)
        out=np.empty_like(a)
        assert call('depthwise',a,w,b,out)
        padded=np.pad(a.astype(float),((15,15),(0,0)))
        check(out,np.einsum('ijk,jk->ij',np.lib.stride_tricks.sliding_window_view(padded,31,axis=0),w)+b)
    for bad in [np.zeros(1026,np.float32),np.array([1,np.nan],np.float32)]:
        assert not call('softmax',bad)
    print('Softmax, SiLU, residual and 31-tap grouped convolution matched NumPy.')
    # Verify both the four-row remainder path and the new five-row kernel.
    for k,n in [(176,176),(176,704),(704,176)]:
        matrix=rand(k,n)*np.float32(.05)
        packed=np.empty_like(matrix)
        assert call('pack',matrix,k,n,packed)
        for rows in [4,8,16,20,196,200]:
            x=rand(rows,k)
            y=np.empty((rows,n),dtype=np.float32)
            assert call('linear',x,packed,k,n,y)
            check(y,x.astype(float)@matrix.astype(float))
    print('Three projections matched NumPy at six row counts each.')
