# free signals: https://194-242-56-10.sslip.io/m/gh
"""Animated explainer for the hedged short-put structure.

Render with:  manim -qm animation/strategy.py Strategy

Chart beats only, about half a minute: the recovered book named as
listed Deribit instruments (BTC-28AUG26 / BTC-25SEP26 puts, an
OI-bounded candidate, since expiry is not visible on-chain), the
delta-neutral combination, the crash branch where the book's delta
swells toward 3,000 against a static 1,400 hedge, the rally that first
burns the 65k cluster (the 200 BTC bought back on Aug 5) and then
unwinds the stop ladder tranche by tranche, and the terminal PnL with
its crash tail.
"""
from manim import *

LOWER = [64885, 64900, 64976, 64990]
TRIG = [64985, 65015, 65047, 65080, 65114, 65150, 65187, 65226, 65268,
        65311, 65357, 65406, 65457, 65513, 65572, 65636, 65705, 65780,
        65863, 65956, 66060, 66180, 66319, 66487, 66697, 66978, 67402,
        68254]
SPOT = 64.5
BLUE, GREEN, RED, YELLOW, GREY = "#58C4DD", "#83C167", "#E65C4F", "#FFFF00", "#888888"
TEX_TEMPLATE = TexTemplate(tex_compiler="xelatex", output_format=".xdv")


def Label(text, **kwargs):
    """Render literal label text through the TeX/SVG layout engine."""
    kwargs.pop("line_spacing", None)
    if "font_size" in kwargs:
        kwargs["font_size"] *= 1.25
    literal = str(text)
    for plain, escaped in (
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("^", r"\textasciicircum{}"),
        ("~", r"\textasciitilde{}"),
        ("\n", r"\\"),
    ):
        literal = literal.replace(plain, escaped)
    return Tex(r"\textsf{" + literal + "}", tex_template=TEX_TEMPLATE,
               **kwargs)


def k(x):
    return x / 1000.0


class Strategy(Scene):
    def construct(self):
        self.camera.background_color = "#101010"

        # ---- axes and the book ----
        axes = Axes(x_range=[56, 72, 2], y_range=[-200, 3200, 800],
                    x_length=10.5, y_length=5.2,
                    axis_config={"color": GREY, "stroke_width": 1.5,
                                 "include_numbers": False},
                    tips=False)
        xtl = VGroup(*[Label(f"{xv}", font_size=14, color=GREY).move_to(
            axes.coords_to_point(xv, -200) + DOWN * 0.28)
            for xv in range(56, 73, 2)])
        ytl = VGroup(*[Label(f"{yv}", font_size=14, color=GREY).move_to(
            axes.coords_to_point(56, yv) + LEFT * 0.5)
            for yv in (0, 1500, 3000)])
        xlab = Label("BTC price, $k", font_size=18, color=GREY)
        xlab.next_to(axes.coords_to_point(71.6, -200), DOWN, buff=0.5)
        ylab = Label("book delta, BTC", font_size=18, color=GREY)
        ylab.rotate(PI / 2)
        ylab.next_to(axes.coords_to_point(56, 1500), LEFT, buff=0.75)
        self.play(Create(axes), FadeIn(xtl), FadeIn(ytl),
                  FadeIn(xlab), FadeIn(ylab))

        # delta curve: 1600 below 65k, 200 burned at the lower cluster,
        # then 50 per rung to zero by 68.3k
        pts = [(56, 1600), (64.9, 1600), (65.0, 1400)]
        for i, p in enumerate(TRIG):
            pts.append((k(p), 1400 - 50 * (i + 1)))
        pts.append((72, 0))
        delta = VMobject(stroke_color=YELLOW, stroke_width=3)
        delta.set_points_as_corners([axes.coords_to_point(x, y)
                                     for x, y in pts])
        dlab = Label("fitted book: short ~3,100 BTC of Deribit puts, delta +1,500",
                    font_size=20, color=YELLOW)
        dlab.to_corner(UR).shift(DOWN * 0.4)
        tickets = VGroup(*[Label(t, font_size=15, color=YELLOW) for t in (
            "SELL 778  BTC-28AUG26-64000-P",
            "SELL 740  BTC-28AUG26-65000-P",
            "SELL 632  BTC-25SEP26-64000-P",
            "SELL 644  BTC-25SEP26-65000-P",
            "SELL 288  BTC-25SEP26-66000-P",
        )]).arrange(DOWN, aligned_edge=LEFT, buff=0.12)
        tickets.next_to(dlab, DOWN, buff=0.22).align_to(dlab, RIGHT)
        caveat = Label("expiry is not visible on-chain: this split is bounded\n"
                      "by Deribit open interest, candidate not attribution",
                      font_size=15, color=GREY, line_spacing=0.85)
        caveat.next_to(tickets, DOWN, buff=0.18).align_to(tickets, RIGHT)
        self.play(Create(delta), FadeIn(dlab))
        self.play(FadeIn(tickets), FadeIn(caveat))
        self.wait(1.6)
        self.play(FadeOut(caveat))

        # strikes as ticks: lower cluster + ladder
        lticks = VGroup(*[Line(axes.coords_to_point(k(p), -70),
                               axes.coords_to_point(k(p), 70),
                               color=RED, stroke_width=2.5)
                          for p in LOWER])
        ticks = VGroup(*[Line(axes.coords_to_point(k(p), -70),
                              axes.coords_to_point(k(p), 70),
                              color=GREEN, stroke_width=2)
                         for p in TRIG])
        slab = Label("stop triggers 65.0k to 68.3k\n50 BTC of hedge each",
                    font_size=16, color=GREEN, line_spacing=0.9)
        slab.move_to(axes.coords_to_point(69.9, 560))
        self.play(FadeIn(lticks), FadeIn(ticks), FadeIn(slab))
        self.wait(0.8)

        # ---- the hedge ----
        hedge = Label("hedge: short 1,600 BTC perps", font_size=20, color=BLUE)
        net = Label("delta-neutral at spot: collect premium, carry no direction",
                   font_size=20, color=WHITE)
        hedge.to_corner(UL).shift(RIGHT * 0.3 + DOWN * 0.2)
        net.next_to(hedge, DOWN, buff=0.3, aligned_edge=LEFT)
        spot_dot = Dot(axes.coords_to_point(SPOT, 0), color=WHITE, radius=0.07)
        spot_lab = Label("spot 64.5k", font_size=16, color=WHITE)
        spot_lab.next_to(spot_dot, DOWN, buff=0.15)
        self.play(FadeIn(hedge), FadeIn(net), GrowFromCenter(spot_dot),
                  FadeIn(spot_lab))
        self.wait(1.2)

        # ---- crash: the delta the hedge does not cover ----
        # BS delta of the named book (mark IVs) as price falls
        CRASH = [(56.3, 2778), (58, 2608), (60, 2333), (62, 1985),
                 (63, 1793), (64.5, 1498)]
        ccurve = VMobject(stroke_color=RED, stroke_width=3)
        ccurve.set_points_smoothly([axes.coords_to_point(x, y)
                                    for x, y in CRASH])
        hline = DashedLine(axes.coords_to_point(56.3, 1400),
                           axes.coords_to_point(64.9, 1400),
                           color=BLUE, stroke_width=2.5)
        hlab = Label("perp hedge stays 1,400", font_size=16, color=BLUE)
        hlab.next_to(axes.coords_to_point(60.8, 1400), DOWN, buff=0.15)
        gap = DoubleArrow(axes.coords_to_point(57.2, 1400),
                          axes.coords_to_point(57.2, 2680),
                          color=RED, buff=0, stroke_width=3,
                          max_tip_length_to_length_ratio=0.06)
        glab = Label("~1,300 BTC\nunhedged", font_size=15, color=RED)
        glab.next_to(gap, RIGHT, buff=0.12)
        clab = Label("in a crash the puts' delta grows toward 3,000 while the\n"
                    "hedge holds 1,400: below the band, ~-$1.7M per $1k",
                    font_size=18, color=RED)
        clab.to_edge(DOWN, buff=0.5)
        self.play(MoveAlongPath(spot_dot,
                                Line(axes.coords_to_point(SPOT, 0),
                                     axes.coords_to_point(56.5, 0)),
                                run_time=1.2),
                  Create(ccurve), FadeIn(hline), FadeIn(hlab),
                  FadeOut(spot_lab), FadeOut(slab))
        self.play(FadeIn(gap), FadeIn(glab), FadeIn(clab))
        self.wait(1.8)
        self.play(FadeOut(VGroup(ccurve, hline, hlab, gap, glab, clab)),
                  FadeIn(slab),
                  MoveAlongPath(spot_dot,
                                Line(axes.coords_to_point(56.5, 0),
                                     axes.coords_to_point(SPOT, 0)),
                                run_time=0.8))

        # ---- rally: first the 65k cluster, then the ladder ----
        counter = Label("-1600", font_size=26, color=BLUE)
        clab = Label("perp hedge", font_size=16, color=GREY)
        grp = VGroup(counter, clab).arrange(RIGHT, buff=0.25)
        grp.to_corner(UL).shift(RIGHT * 0.3 + DOWN * 1.6)
        self.play(FadeIn(grp))

        self.play(MoveAlongPath(
            spot_dot, Line(axes.coords_to_point(SPOT, 0),
                           axes.coords_to_point(65.0, 0)), run_time=1.0))
        for i, p in enumerate(LOWER):
            nxt = LOWER[i + 1] if i + 1 < len(LOWER) else 65000.0
            self.play(
                MoveAlongPath(spot_dot, Line(axes.coords_to_point(k(p), 0),
                                             axes.coords_to_point(k(nxt), 0)),
                              run_time=0.2),
                lticks[i].animate.set_color(GREY).set_opacity(0.25),
                Transform(counter, Label(f"{-1600 + 50 * (i + 1)}",
                                        font_size=26,
                                        color=BLUE).move_to(counter)),
                run_time=0.2)
        note1 = Label("Aug 5: 200 BTC bought back at ~65k as the lower\n"
                     "cluster burned (and liquidation pressed)",
                     font_size=18, color=WHITE)
        note1.to_edge(DOWN, buff=0.5)
        self.play(FadeIn(note1))
        self.wait(1.0)

        self.play(MoveAlongPath(
            spot_dot, Line(axes.coords_to_point(65.0, 0),
                           axes.coords_to_point(k(TRIG[0]), 0)),
            run_time=0.6), FadeOut(note1))
        for i, p in enumerate(TRIG):
            nxt = TRIG[i + 1] if i + 1 < len(TRIG) else 70000.0
            self.play(
                MoveAlongPath(spot_dot, Line(axes.coords_to_point(k(p), 0),
                                             axes.coords_to_point(k(nxt), 0)),
                              run_time=0.12),
                ticks[i].animate.set_color(GREY).set_opacity(0.25),
                Transform(counter, Label(f"{-1400 + 50 * (i + 1)}",
                                        font_size=26,
                                        color=BLUE).move_to(counter)),
                run_time=0.12)
        unwind = Label("each crossed strike kills 50 BTC of delta;\n"
                      "the matching stop buys back that hedge tranche",
                      font_size=18, color=WHITE)
        unwind.to_edge(DOWN, buff=0.5)
        self.play(FadeIn(unwind))
        self.wait(1.2)
        self.play(FadeOut(VGroup(axes, xtl, ytl, xlab, ylab, delta, dlab,
                                 tickets, lticks, ticks, slab, hedge, net,
                                 grp, spot_dot, unwind)))

        # ---- terminal pnl ----
        ax2 = Axes(x_range=[54, 72, 2], y_range=[-10, 10, 5], x_length=10.5,
                   y_length=3.6,
                   axis_config={"color": GREY, "stroke_width": 1.5,
                                "include_numbers": False},
                   tips=False)
        xtl2 = VGroup(*[Label(f"{xv}", font_size=14, color=GREY).move_to(
            ax2.coords_to_point(xv, -10) + DOWN * 0.28)
            for xv in range(54, 73, 2)])
        xlab2 = Label("BTC terminal price, $k", font_size=18, color=GREY)
        xlab2.next_to(ax2.coords_to_point(71.8, -10), DOWN, buff=0.5)
        ylab2 = Label("terminal PnL, $M", font_size=18, color=GREY)
        ylab2.rotate(PI / 2)
        ylab2.next_to(ax2.coords_to_point(54, 0), LEFT, buff=0.75)
        ytl2 = VGroup(*[Label(f"{yv:+d}", font_size=14, color=GREY).move_to(
            ax2.coords_to_point(54, yv) + LEFT * 0.5)
            for yv in (-10, -5, 0, 5, 10)])
        prof_pts = [(54, -9.6), (56, -6.3), (60, 0.5), (64, 7.2), (65, 7.5),
                    (68.3, 6.7), (72, 6.7)]
        prof = VMobject(stroke_color=GREEN, stroke_width=3)
        prof.set_points_as_corners([ax2.coords_to_point(x, y)
                                    for x, y in prof_pts])
        band_start = DashedLine(ax2.coords_to_point(65, -10),
                                ax2.coords_to_point(65, 7.5), color=YELLOW,
                                stroke_width=1.5)
        band_end = DashedLine(ax2.coords_to_point(68.3, -10),
                              ax2.coords_to_point(68.3, 6.7), color=YELLOW,
                              stroke_width=1.5)
        start_lab = Label("first stop 65.0", font_size=13, color=YELLOW)
        start_lab.next_to(ax2.coords_to_point(65, -10), UP, buff=0.18)
        end_lab = Label("ladder cap 68.3", font_size=13, color=YELLOW)
        end_lab.next_to(ax2.coords_to_point(68.3, -10), UP, buff=0.18)
        plab = Label("terminal PnL: +$6.7M above the band, premium kept",
                    font_size=20, color=GREEN)
        plab.to_corner(UR).shift(DOWN * 0.3)
        risk = Label("crash is the losing tail: -$1.7M per $1k below it",
                    font_size=20, color=RED)
        risk.next_to(plab, DOWN, buff=0.35)
        self.play(Create(ax2), FadeIn(xtl2), FadeIn(ytl2), FadeIn(xlab2),
                  FadeIn(ylab2), Create(prof), Create(band_start),
                  Create(band_end), FadeIn(start_lab), FadeIn(end_lab),
                  FadeIn(plab), FadeIn(risk))
        self.wait(2.0)
