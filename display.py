"""Windows-native text and logical coordinates for the tracker canvases."""
import ctypes
import tkinter as tk
from functools import lru_cache
from PIL import Image, ImageDraw, ImageTk

user = ctypes.windll.user32


def enable_dpi():
    # Must run before any toolkit loads a window or queries screen dimensions.
    try:
        if user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except AttributeError:
        pass
    user.SetProcessDPIAware()


def dpi_scale(hwnd):
    try:
        dpi = user.GetDpiForWindow(hwnd) or user.GetDpiForSystem()
    except AttributeError:
        dpi = 96
    return max(1, dpi / 96)


def fit_scale(dpi, screen_w, screen_h):
    return max(1, min(dpi, (screen_w - 24) / 930, (screen_h - 88) / 620))


class Surface(tk.Canvas):
    """Keep the native text renderer. Scale geometry before drawing, never the page."""
    def __init__(self, parent, scale, **kwargs):
        self.factor = scale
        self.photos = []
        self.bindings = []
        super().__init__(parent, **kwargs)

    def px(self, value):
        return round(value * self.factor)

    def delete(self, *items):
        super().delete(*items)
        if items == ("all",):
            self.photos.clear()
            for name in self.bindings:
                self.deletecommand(name)
            self.bindings.clear()

    def action(self, item, event, callback):
        self.bindings.append(self.tag_bind(item, event, callback))

    def create_text(self, x, y, **opts):
        face, size, weight = opts["font"]
        opts["font"] = (face, self.px(size), weight)
        return super().create_text(self.px(x), self.px(y), **opts)

    def create_image(self, x, y, **opts):
        return super().create_image(self.px(x), self.px(y), **opts)

    def shape(self, draw, coords, opts):
        if "width" in opts:
            opts["width"] = self.px(opts["width"])
        return draw(*map(self.px, coords), **opts)

    def create_line(self, *coords, **opts):
        return self.shape(super().create_line, coords, opts)

    def create_rectangle(self, *coords, **opts):
        return self.shape(super().create_rectangle, coords, opts)

    def create_oval(self, *coords, **opts):
        return self.shape(super().create_oval, coords, opts)

    def create_polygon(self, *coords, **opts):
        return self.shape(super().create_polygon, coords, opts)

    def tile(self, x, y, w, h, color, radius, edge=""):
        key = (max(1, self.px(w)), max(1, self.px(h)), self.px(radius), edge)
        im = rounded(self._root(), *key, color)
        self.photos.append(im)
        return self.create_image(x, y, image=im, anchor="nw")

    def glyph(self, name, x, y, color, size=18):
        im = symbol(self._root(), name, color, self.px(size))
        self.photos.append(im)
        return self.create_image(x, y, image=im)


@lru_cache(maxsize=96)
def rounded(root, w, h, r, border, fill):
    z = 3
    im = Image.new("RGBA", (w*z, h*z))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w*z-1, h*z-1), radius=min(r,w/2,h/2)*z,
                                          fill=fill, outline=border or None, width=z)
    return ImageTk.PhotoImage(im.resize((w,h), Image.Resampling.LANCZOS), master=root)


@lru_cache(maxsize=96)
def symbol(root, name, color, size):
    # Tiny, reusable line icons, in a 24-unit grid.
    z = 4
    im = Image.new("RGBA", (24*z,24*z))
    pen = ImageDraw.Draw(im)
    def line(*points):
        pen.line(tuple(p*z for p in points), fill=color, width=2*z, joint="curve")
        for x,y in (points[:2], points[-2:]):
            pen.ellipse(((x-1)*z,(y-1)*z,(x+1)*z,(y+1)*z),fill=color)
    def ring(a,b,c,d):
        pen.ellipse((a*z,b*z,c*z,d*z),outline=color,width=2*z)
    def rect(a,b,c,d,r=2):
        pen.rounded_rectangle((a*z,b*z,c*z,d*z),r*z,outline=color,width=2*z)
    if name == "play":
        pen.polygon((6*z,3*z,21*z,12*z,6*z,21*z), fill=color)
    elif name == "pause":
        for x in (5,14):
            pen.rounded_rectangle((x*z,4*z,(x+5)*z,20*z),z,fill=color)
    elif name == "chart":
        line(3,4,3,20,21,20)
        line(7,14,12,9,15,12,21,5)
    elif name == "pulse":
        line(2,12,7,12,10,4,14,20,17,12,22,12)
    elif name == "list":
        rect(4,2,20,22,3)
        for y in (7,12,17):
            line(9,y,15,y)
    elif name == "folder":
        line(2,18,2,5,9,5,12,8,21,8,21,11)
        line(2,19,6,11,22,11,18,19,2,19)
    elif name == "screen":
        rect(2,3,22,18,3)
        rect(11,9,19,15,1)
        line(8,21,16,21)
    elif name == "storage":
        rect(2,4,22,12)
        rect(2,12,22,20)
        line(6,8,8,8)
        line(6,16,8,16)
    elif name == "calendar":
        rect(3,5,21,21,3)
        line(4,10,20,10)
        for x in (8,16):
            line(x,3,x,7)
    elif name == "plus":
        line(12,4,12,20)
        line(4,12,20,12)
    elif name == "toss":
        ring(2,2,22,22)
        line(12,6,17,12,12,18,7,12,12,6)
    elif name in ("first","second"):
        line(5,13,12,6,19,13)
        if name=="second":
            line(5,19,12,12,19,19)
        else:
            line(12,7,12,20)
    return ImageTk.PhotoImage(im.resize((size,size),Image.Resampling.LANCZOS),master=root)
