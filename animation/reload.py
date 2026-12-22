"""Explainer for the Aug 7 stop-out and delta reload.

Render with:  manim -qh animation/reload.py Reload

Chart beats only: the rally to 65,356 that triggers the first 10 rungs
(500 BTC bought back, -$478k realized on a live loss counter, the 11th
rung missed by $1), the ladder cancelled and re-posted 65,287-68,237
with the first stop $19 inside the liquidation price, a Black-Scholes
interlude (the terminal-price bell sliding with spot, the ITM-probability
mass left of the strike = the put's delta), and the retrace that reloads
the book's delta up the same curve while the desk re-adds only 30 BTC,
leaving ~500 BTC of the gap open rather than paying the whipsaw toll
again. Ends with the updated expected terminal PnL.
"""
import math

from manim import *


OLD_TRIG = [64985, 65015, 65047, 65080, 65114, 65150, 65187, 65226, 65268,
            65311, 65357, 65406, 65457, 65513, 65572, 65636, 65705, 65780,
            65863, 65956, 66060, 66180, 66319, 66487, 66697, 66978, 67402,
            68254]
NEW_TRIG = [65287, 65340, 65389, 65441, 65496, 65555, 65619, 65688, 65764,
            65847, 65939, 66044, 66163, 66302, 66470, 66680, 66962, 67385,
            68237]
SPOT0 = 64.5
HIGH = 65.356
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


class Reload(Scene):
    def construct(self):
        self.camera.background_color = "#101010"

        axes = Axes(x_range=[63.5, 69, 1], y_range=[-150, 1650, 400],
                    x_length=10.5, y_length=5.2,
                    axis_config={"color": GREY, "stroke_width": 1.5,
                                 "include_numbers": False},
                    tips=False)
        xtl = VGroup(*[Label(f"{xv}", font_size=14, color=GREY).move_to(
            axes.coords_to_point(xv, -150) + DOWN * 0.28)
            for xv in (64, 65, 66, 67, 68)])
        ytl = VGroup(*[Label(f"{yv}", font_size=14, color=GREY).move_to(
            axes.coords_to_point(63.5, yv) + LEFT * 0.5)
            for yv in (0, 700, 1400)])
        xlab = Label("BTC price, $k", font_size=18, color=GREY)
        xlab.next_to(axes.coords_to_point(68.6, -150), DOWN, buff=0.5)
        ylab = Label("BTC", font_size=18, color=GREY)
        ylab.rotate(PI / 2)
        ylab.next_to(axes.coords_to_point(63.5, 750), LEFT, buff=0.75)
        self.play(Create(axes), FadeIn(xtl), FadeIn(ytl),
                  FadeIn(xlab), FadeIn(ylab))

        # book delta schedule (yellow) and the old ladder
        pts = [(63.5, 1450), (64.985, 1400)]
        for i, p in enumerate(OLD_TRIG):
            pts.append((k(p), 1400 - 50 * (i + 1)))
        delta = VMobject(stroke_color=YELLOW, stroke_width=3)
        delta.set_points_as_corners([axes.coords_to_point(x, y)
                                     for x, y in pts])

        def dy(x):
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                if x0 <= x <= x1:
                    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
            return pts[0][1] if x < pts[0][0] else pts[-1][1]

        def dpath(a, b, n=30):
            xs = [a + (b - a) * i / n for i in range(n + 1)]
            v = VMobject()
            v.set_points_as_corners([axes.coords_to_point(x, dy(x))
                                     for x in xs])
            return v
        dlab = Label("book delta: short ~3,000 BTC of puts", font_size=18,
                    color=YELLOW)
        dlab.to_corner(UR).shift(DOWN * 0.35)
        ticks = VGroup(*[Line(axes.coords_to_point(k(p), -60),
                              axes.coords_to_point(k(p), 60),
                              color=GREEN, stroke_width=2)
                         for p in OLD_TRIG])
        hline = DashedLine(axes.coords_to_point(63.5, 1400),
                           axes.coords_to_point(69, 1400),
                           color=BLUE, stroke_width=2.5)
        counter = Label("-1400", font_size=26, color=BLUE)
        hlab = Label("perp hedge", font_size=16, color=GREY)
        counter.to_corner(UL).shift(RIGHT * 0.3 + DOWN * 0.2)
        hlab.next_to(counter, RIGHT, buff=0.25)
        grp = VGroup(counter, hlab)
        loss = Label("-$0k", font_size=22, color=RED)
        llab = Label("realized on stops", font_size=14, color=GREY)
        loss.next_to(counter, DOWN, buff=0.18, aligned_edge=RIGHT)
        llab.next_to(loss, RIGHT, buff=0.25)
        lgrp = VGroup(loss, llab)
        spot_dot = Dot(axes.coords_to_point(SPOT0, 0), color=WHITE,
                       radius=0.07)
        delta_dot = Dot(axes.coords_to_point(SPOT0, dy(SPOT0)), color=YELLOW,
                        radius=0.07)
        cap0 = Label("Aug 7, 11:21 UTC: the ladder meets its first test",
                    font_size=18, color=WHITE)
        cap0.to_edge(DOWN, buff=0.5)
        self.play(Create(delta), FadeIn(dlab), FadeIn(ticks), FadeIn(hline),
                  FadeIn(grp), FadeIn(lgrp), GrowFromCenter(spot_dot),
                  GrowFromCenter(delta_dot), FadeIn(cap0))
        self.wait(1.2)

        # ---- beat 1: rally to 65,356 fires the first 10 rungs ----
        # rising price pulls the puts away from their strikes: delta sheds
        # along the curve, and each crossed rung buys the hedge down with it
        self.play(MoveAlongPath(
            spot_dot, Line(axes.coords_to_point(SPOT0, 0),
                           axes.coords_to_point(k(OLD_TRIG[0]), 0)),
            run_time=0.8),
            MoveAlongPath(delta_dot, dpath(SPOT0, k(OLD_TRIG[0])),
                          run_time=0.8),
            FadeOut(cap0))
        cum = 0.0
        for i in range(10):
            nxt = OLD_TRIG[i + 1] if i < 9 else 65356
            lvl = 1400 - 50 * (i + 1)
            cum += 50 * (OLD_TRIG[i] - 64202.4)  # buyback above entry
            self.play(
                MoveAlongPath(spot_dot,
                              Line(axes.coords_to_point(k(OLD_TRIG[i]), 0),
                                   axes.coords_to_point(k(nxt), 0)),
                              run_time=0.18),
                MoveAlongPath(delta_dot, dpath(k(OLD_TRIG[i]), k(nxt)),
                              run_time=0.18),
                ticks[i].animate.set_color(RED).set_opacity(0.35),
                hline.animate.move_to(axes.coords_to_point(66.25, lvl)),
                Transform(counter, Label(f"{-lvl}", font_size=26,
                                        color=BLUE).move_to(counter)
                          .align_to(counter, RIGHT)),
                Transform(loss, Label(f"-${cum / 1000:,.0f}k", font_size=22,
                                     color=RED).move_to(loss).align_to(loss, RIGHT)),
                run_time=0.18)
        self.play(Transform(loss, Label("-$478k", font_size=22, color=RED)
                            .move_to(loss).align_to(loss, RIGHT)),
                  Flash(loss, color=RED, flash_radius=0.6), run_time=0.5)
        cap1 = Label("rising price pulls the puts out of the money: their delta\n"
                    "slides down the curve, and ten stops buy the hedge down\n"
                    "with it - 500 BTC at ~65,140, -$478k realized",
                    font_size=17, color=RED)
        cap1.to_edge(DOWN, buff=0.35)
        match = Label("delta ~900 = hedge 900:\nstill neutral at the top",
                     font_size=14, color=WHITE, line_spacing=0.85)
        match.move_to(axes.coords_to_point(66.9, 1130))
        miss = Label("rung 11 at 65,357:\nmissed by $1", font_size=14,
                    color=WHITE)
        miss.next_to(axes.coords_to_point(k(OLD_TRIG[10]), 60), UP, buff=0.15)
        miss.shift(RIGHT * 0.4)
        marrow = Arrow(miss.get_bottom() + DOWN * 0.05,
                       axes.coords_to_point(k(OLD_TRIG[10]), 70),
                       color=WHITE, stroke_width=2, buff=0.05,
                       max_tip_length_to_length_ratio=0.12)
        self.play(FadeIn(cap1), FadeIn(match))
        self.play(Indicate(ticks[10], color=WHITE), FadeIn(miss),
                  FadeIn(marrow))
        self.wait(1.6)

        # ---- beat 2: ladder cancelled and re-posted ----
        new_ticks = VGroup(*[Line(axes.coords_to_point(k(p), -60),
                                  axes.coords_to_point(k(p), 60),
                                  color=GREEN, stroke_width=2)
                             for p in NEW_TRIG])
        cap2 = Label("the surviving 18 stops are cancelled; a fresh ladder\n"
                    "of 19 x 50 BTC is posted at 65,287-68,237",
                    font_size=18, color=GREEN)
        cap2.to_edge(DOWN, buff=0.5)
        self.play(FadeOut(cap1), FadeOut(miss), FadeOut(marrow),
                  FadeOut(match))
        self.play(FadeOut(VGroup(*ticks[10:])), FadeIn(cap2))
        self.play(FadeIn(new_ticks))
        self.wait(0.6)

        # liquidation detail: first stop $19 inside the liq price
        inset = RoundedRectangle(width=3.4, height=2.1, corner_radius=0.12,
                                 color=GREY, stroke_width=1.5)
        inset.to_corner(UR).shift(DOWN * 1.2 + LEFT * 0.1)
        s_line = Line(inset.get_center() + LEFT * 0.5 + DOWN * 0.15,
                      inset.get_center() + LEFT * 0.5 + UP * 0.55,
                      color=GREEN, stroke_width=3)
        l_line = Line(inset.get_center() + RIGHT * 0.5 + DOWN * 0.15,
                      inset.get_center() + RIGHT * 0.5 + UP * 0.55,
                      color=RED, stroke_width=3)
        s_t = Label("stop\n65,287", font_size=13, color=GREEN,
                   line_spacing=0.8).next_to(s_line, DOWN, buff=0.08)
        l_t = Label("liq\n65,307", font_size=13, color=RED,
                   line_spacing=0.8).next_to(l_line, DOWN, buff=0.08)
        gap_t = Label("$19", font_size=14, color=WHITE)
        gap_t.move_to((s_line.get_top() + l_line.get_top()) / 2 + UP * 0.16)
        inset_grp = VGroup(inset, s_line, l_line, s_t, l_t, gap_t)
        cap2b = Label("the first stop sits $19 inside the liquidation price:\n"
                     "the hedge is designed to fire just before the account dies",
                     font_size=18, color=WHITE)
        cap2b.to_edge(DOWN, buff=0.5)
        self.play(FadeOut(dlab), FadeIn(inset_grp),
                  FadeOut(cap2), FadeIn(cap2b))
        self.wait(1.8)
        self.play(FadeOut(inset_grp), FadeOut(cap2b))

        # ---- beat 2.5: the Black-Scholes mechanism behind the reload ----
        # a put's delta is (about) the risk-neutral probability it expires
        # in the money: the area of the terminal-price distribution left of
        # the strike. Moving spot slides the whole bell, so that area - and
        # with it the delta - breathes with every tick of the underlying.
        card = Rectangle(width=15, height=9, fill_color="#101010",
                         fill_opacity=1.0, stroke_width=0)
        bs_title = Label("delta reload under Black-Scholes", font_size=20,
                        color=WHITE)
        bs_title.move_to(UP * 3.2)
        form = Label("put delta = N(-d1) ~ P(price at expiry < strike),   "
                    "d1 = [ln(S/K) + s^2T/2] / s vT",
                    font_size=15, color=YELLOW)
        form.next_to(bs_title, DOWN, buff=0.22)
        bx = Axes(x_range=[56, 76, 4], y_range=[0, 1.2, 1],
                  x_length=9.2, y_length=2.9,
                  axis_config={"color": GREY, "stroke_width": 1.5,
                               "include_numbers": False}, tips=False)
        bx.move_to(DOWN * 0.35)
        bxt = VGroup(*[Label(f"{xv}", font_size=13, color=GREY).move_to(
            bx.coords_to_point(xv, 0) + DOWN * 0.25)
            for xv in (60, 65, 70)])
        st = 0.31 * math.sqrt(20 / 365)  # sigma*sqrt(T), 65k put ~20d out

        def bell(S):
            f = lambda x: math.exp(
                -(math.log(x / S) + 0.5 * st * st) ** 2 / (2 * st * st)) / x
            m = max(f(56 + 20 * i / 200) for i in range(201))
            return lambda x: f(x) / m

        g1 = bx.plot(bell(HIGH), x_range=[56, 76], color=BLUE,
                     stroke_width=2.5)
        g2 = bx.plot(bell(64.5), x_range=[56, 76], color=BLUE,
                     stroke_width=2.5)
        a1 = bx.get_area(g1, x_range=[56, 65], color=RED, opacity=0.4)
        a2 = bx.get_area(g2, x_range=[56, 65], color=RED, opacity=0.4)
        kline = DashedLine(bx.coords_to_point(65, 0),
                           bx.coords_to_point(65, 1.12),
                           color=WHITE, stroke_width=2)
        klab = Label("strike 65k", font_size=13, color=WHITE)
        klab.next_to(kline, UP, buff=0.08)
        s1 = Dot(bx.coords_to_point(65.356, 0), color=WHITE, radius=0.06)
        slab = Label("spot", font_size=13, color=WHITE)
        slab.next_to(s1, DOWN, buff=0.3)
        d1t = Label("area = delta: 0.46 per put", font_size=15, color=RED)
        d1t.move_to(bx.coords_to_point(60.2, 0.85))
        d2t = Label("area = delta: 0.53 per put", font_size=15, color=RED)
        d2t.move_to(d1t)
        bs_cap = Label("spot falls -> the whole bell slides left -> more mass below the\n"
                      "strike -> every put's delta grows: the book re-loads toward ~1,430",
                      font_size=15, color=WHITE)
        bs_cap.move_to(DOWN * 3.2)
        self.play(FadeIn(card), FadeIn(bs_title), FadeIn(form))
        self.play(Create(bx), FadeIn(bxt), Create(g1), FadeIn(kline),
                  FadeIn(klab), FadeIn(a1), FadeIn(d1t), FadeIn(s1),
                  FadeIn(slab))
        self.wait(1.2)
        self.play(Transform(g1, g2), Transform(a1, a2),
                  Transform(d1t, d2t),
                  s1.animate.move_to(bx.coords_to_point(64.5, 0)),
                  slab.animate.next_to(
                      Dot(bx.coords_to_point(64.5, 0)), DOWN, buff=0.3),
                  FadeIn(bs_cap), run_time=1.6)
        self.wait(2.2)
        self.play(FadeOut(VGroup(card, bs_title, form, bx, bxt, g1, a1,
                                 kline, klab, s1, slab, d1t, bs_cap)))

        # ---- beat 3: retrace reloads delta, only 30 BTC re-added ----
        # the same curve read right-to-left: price falling back toward the
        # strikes raises the odds the puts finish in the money, so delta
        # climbs back up - but the hedge line stays where the stops left it
        cap3 = Label("the fade to 64.5k puts the strikes back in reach: the odds\n"
                    "the puts finish in the money - their delta - climb back up\n"
                    "the same curve. the hedge does not follow: stops are one-way",
                    font_size=17, color=WHITE)
        cap3.to_edge(DOWN, buff=0.35)
        self.play(MoveAlongPath(
            spot_dot, Line(axes.coords_to_point(HIGH, 0),
                           axes.coords_to_point(SPOT0, 0)), run_time=2.0),
            MoveAlongPath(delta_dot, dpath(HIGH, SPOT0), run_time=2.0),
            FadeIn(cap3))
        self.play(Flash(delta_dot, color=YELLOW, flash_radius=0.35))
        self.wait(1.6)

        add = Label("+30 BTC @ 64,513", font_size=15, color=BLUE)
        add.next_to(axes.coords_to_point(64.05, 930), DOWN, buff=0.5)
        self.play(FadeOut(cap3),
                  hline.animate.move_to(axes.coords_to_point(66.25, 930)),
                  Transform(counter, Label("-930", font_size=26,
                                          color=BLUE).move_to(counter)
                            .align_to(counter, RIGHT)),
                  FadeIn(add))
        gap = DoubleArrow(axes.coords_to_point(64.2, 930),
                          axes.coords_to_point(64.2, 1425),
                          color=RED, buff=0, stroke_width=3,
                          max_tip_length_to_length_ratio=0.10)
        glab = Label("~500 BTC\ndelta reloaded,\nhedge not reloaded", font_size=14,
                    color=RED, line_spacing=0.85)
        glab.next_to(gap, RIGHT, buff=0.12)
        cap4 = Label("re-adding all 500 risks paying the $478k toll again:\n"
                    "short gamma - the hedge always trades in the losing direction",
                    font_size=18, color=RED)
        cap4.to_edge(DOWN, buff=0.5)
        epnl = VGroup(
            Label("expected terminal PnL now", font_size=16, color=WHITE),
            Label("above 68.2k:  +$6.5M", font_size=16, color=GREEN),
            Label("at 56k:  -$10.8M (was -$6.3M)", font_size=16, color=RED),
        ).arrange(DOWN, aligned_edge=LEFT, buff=0.14)
        epnl.to_corner(UR).shift(DOWN * 0.35)
        self.play(FadeIn(gap), FadeIn(glab), FadeIn(cap4), FadeIn(epnl))
        self.wait(2.8)
