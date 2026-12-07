"""Recover clean transparency on approved white gaps and the existing cutout edge."""
from scipy import ndimage
import numpy as np
from PIL import Image

def clean_white_matte(image, seeds, character, emotion):
    """Apply annotated seeds to enclosed background without keying out white clothing."""
    rgba=np.array(image.convert('RGBA'))
    rgb=rgba[:,:,:3].astype(np.float32)
    alpha=rgba[:,:,3].astype(np.float32)/255
    bright=rgb.min(axis=2)
    spread=np.ptp(rgb,axis=2)
    near_white=(bright>=251)&(spread<=5)&(alpha>=244/255)
    labels,_=ndimage.label(near_white)
    approved=set()
    for x,y in seeds:
        label=int(labels[y,x])
        if not label:
            raise ValueError(f"Background seed outside strict white at ({x},{y})")
        approved.add(label)
    # On the two dark-haired characters white background has no foreground
    # look-alike in the reviewed regions. The mask and robes are excluded.
    y, x = np.ogrid[:rgba.shape[0], :rgba.shape[1]]
    x = x / rgba.shape[1]
    y = y / rgba.shape[0]
    extra = np.zeros(alpha.shape, dtype=bool)
    if character == "Witch":
        extra = ((y > .22) & ((x < .40) | (x > .64))) | ((y > .19) & (y < .31) & (x < .30))
    elif character == "Shen":
        extra = (y > .06) & (y < .29) & (x > (.68 if emotion == "Normal" else .61))
    elif character == "Fiola" and emotion == "Normal":
        extra = (y > .217) & (y < .287) & (x > .684) & (x < .768)

    # Allow slightly off-white pixels near explicit reviewed background.

    enclosed=np.isin(labels,list(approved))
    if character in {"Witch", "Shen"}:
        enclosed |= extra & (bright>=234) & (spread<=16)
    elif character == "Fiola" and emotion == "Normal":
        enclosed |= extra & (bright>=246) & (spread<=10)
    expanded=ndimage.binary_dilation(enclosed,iterations=7)&(bright>=238)&(spread<=14)
    transparent=alpha<.025
    original_edge=ndimage.binary_dilation(transparent,iterations=5)
    outside_dust=original_edge & (bright>=249) & (spread<=7)
    background=transparent|expanded|outside_dust
    width=max(3,round(rgba.shape[0]/340))
    edge_zone=ndimage.binary_dilation(background,iterations=width)&~background
    reference=(alpha>.97)&~background&~edge_zone
    if not np.any(reference):
        raise ValueError("No intact interior available for edge reconstruction")
    if np.any(edge_zone):
        _,indices=ndimage.distance_transform_edt(~reference,return_indices=True)
        row,col=np.where(edge_zone)
        observed=rgb[row,col]
        foreground=rgb[indices[0,row,col],indices[1,row,col]]
        signal=255-foreground
        strength=np.sum(signal*signal,axis=1)
        coverage=np.sum((255-observed)*signal,axis=1)/np.maximum(strength,1)
        estimate=np.clip(coverage,0,1)
        # Previously soft pixels were already unmatted once. Only correct the
        # opaque white fringe with a nearby darker reference and a valid fit.
        modeled=255-estimate[:,None]*signal
        error=np.mean(np.abs(modeled-observed),axis=1)
        good=(alpha[row,col]>.92)&(estimate<.96)&(strength>2800)&(error<13)
        ri,ci=row[good],col[good]
        rgba[ri,ci,:3]=np.clip(foreground[good],0,255).astype(np.uint8)
        alpha[ri,ci]=np.minimum(alpha[ri,ci],estimate[good])
    alpha[background]=0
    rgba[:,:,3]=np.clip(np.rint(alpha*255),0,255).astype(np.uint8)
    rgba[rgba[:,:,3]==0,:3]=0
    return Image.fromarray(rgba)
