"""Shared drawing primitives for the two Pycairo figures."""
from functools import partial
import cairo


ink = "142f40"
muted = "405c6a"
thin = "dbe4e8"
blue = "11698a"
red = "ae4927"


def color(ctx, c):
    ctx.set_source_rgb(*(v/255 for v in bytes.fromhex(c)))


def box(ctx, x, y, w, h, c):
    color(ctx, c)
    ctx.rectangle(x, y, w, h)
    ctx.fill()


def label(ctx, x, y, text, size=16, c=ink, align=0, bold=False):
    color(ctx, c)
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, int(bold))
    ctx.set_font_size(size)
    ctx.move_to(x-align*ctx.text_extents(text).x_advance, y)
    ctx.show_text(text)


def line(ctx, x, y, xx, yy, c, width=1.):
    color(ctx, c)
    ctx.set_line_width(width)
    ctx.move_to(x, y)
    ctx.line_to(xx, yy)
    ctx.stroke()


def drawing(ctx):
    return tuple(partial(f, ctx) for f in (color, box, label, line))
