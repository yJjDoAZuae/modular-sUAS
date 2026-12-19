# Smoothing a Step in Curvature

Some published shapes are two smooth curves that meet with different curvatures, and sometimes with
slightly different directions. This document derives the curve of continuous curvature that replaces
such a pair, with no rise or fall of curvature of its own, and how far it must lie from them. It is
used for cambered NACA airfoils.

---

## 1. Two curves and one transition

How the curvature is taken from one curve to the other.

### 1.1 Problem statement

Two plane curves $\mathbf p_1(u)$ and $\mathbf p_2(u)$, lengths in m, share a parameter $u$ and meet
at $u_0$. The first is kept ahead of $u_0$ and the second behind. Their difference is

$$
\mathbf E(u) = \mathbf p_2(u) - \mathbf p_1(u), \qquad \mathbf E(u_0) = \mathbf 0.
$$

Across the curves' common direction, $\mathbf E''(u_0)$ is the step in second derivative, $J$, and
$\mathbf E'(u_0)$ is $\varphi$, which is zero where the curves are tangent and otherwise measures the
angle of the corner between them. Both curves are taken as followed at the same pace at $u_0$, so that
$\mathbf E'$ and $\mathbf E''$ have no part along them there: if they are not, the second is followed
through another parameter that starts with the first's pace, which does not change the curve.

Wanted is a curve with a continuous second derivative that is $\mathbf p_1$ far ahead of $u_0$ and
$\mathbf p_2$ far behind it, whose curvature goes from one to the other without turning back.

### 1.2 Derivation

Let the change happen over a window of half width $h$ centered at $m$, with $z = (u - m)/h$ running
from $-1$ to $1$ in it. The even step

$$
S(z) = \frac12 + \frac{35 z - 35 z^3 + 21 z^5 - 5 z^7}{32}
$$

rises from 0 to 1 without turning back, and its first three derivatives are zero at both ends. The
curve in the window is $\mathbf p_1 + \mathbf W$, where

$$
\mathbf W''(u) = S(z)\, \mathbf E''(u), \qquad \mathbf W = \mathbf W' = \mathbf 0 \ \text{at}\ z = -1 .
$$

Its second derivative is $(1 - S)\,\mathbf p_1'' + S\,\mathbf p_2''$, a weighted mean of the two that
moves evenly from the first to the second. At the window's end the second derivative is
$\mathbf p_2''$. The direction and the position need not be $\mathbf p_2$'s.

**Direction.** Where the window is short, $\mathbf E''$ is $J$ throughout, across the curves. Then

$$
W'(m + h) = J h \int_{-1}^{1} S \, dz = J h, \qquad E'(m + h) = \varphi + J\,(m + h - u_0),
$$

and the two are equal where

$$
m = u_0 - \frac{\varphi}{J} .
$$

A corner is therefore taken in by moving the window along the curve: the curve turns by the extra
angle $\varphi$ by changing to the higher curvature earlier, or later. Where $\mathbf E''$ varies, $m$
is the root of $W'(m + h) = E'(m + h)$, found numerically.

**Position.** Write $d = \varphi / J$. With the direction matched,

$$
W(m + h) = J h^2 \int_{-1}^{1} (1 - z)\, S \, dz = \frac{5}{9}\, J h^2, \qquad
E(m + h) = \varphi\,(h - d) + \frac{J (h - d)^2}{2} = \frac{J (h^2 - d^2)}{2},
$$

since $\int S\,dz = 1$ and $\int z S\,dz = 4/9$ over the window. The curve ends the window beside
$\mathbf p_2$, by

$$
\delta = W - E = \frac{J h^2}{18} + \frac{\varphi^2}{2 J} .
$$

Half of $\delta$ is taken by moving the curve ahead of the window, and half by moving the curve behind
it. Each movement fades to zero at the curve's far end as
$1 - 10 t^3 + 15 t^4 - 6 t^5$, with $t$ running from 0 at the window to 1 at that end, so that it
adds no slope or curvature at the window.

### 1.3 Parameterization

The curve departs from the two given by at most about

$$
\frac{|\delta|}{2} = \frac{|J| h^2}{36} + \frac{\varphi^2}{4 |J|} .
$$

The first term sets how wide the window may be for a given distance, and the second is the least
distance a corner can be taken in at, however narrow the window. With $u$ the length along the curve,
$J$ is the step in curvature, in 1/m, and $\varphi$ the corner's angle, in rad.

### 1.4 Bounds and degenerate cases

- **No step.** Where $J = 0$ and $\varphi \ne 0$ no window takes the corner in: $m$ is infinitely far
  away. The less the curvature steps, the farther from the curves a corner pushes the result.
- **The window must stay on the curve.** It is held between $u_0$ and half of the way to each end.
- **The fading changes the curvature** by at most $5.8\,|\delta| / (2 L^2)$, with $L$ the distance to
  the curve's far end, which for a window of a few percent of the curve is far below the step.
- **A step whose curves' curvatures also change quickly beside it** may have a rise or fall between
  them where a narrow window has none; the result is checked, not assumed.

A corner that a given distance does not let the curve take in can still be rounded by letting the
curvature rise above both sides'. A curve that turns by $\varphi$ over a length $\ell$ has a mean
curvature of $\varphi/\ell$ there, and cuts the corner by about $\varphi \ell / 8$ where that
curvature is even, so a distance $D$ allows $\ell \approx 8D/\varphi$ and asks a curvature of about
$\varphi^2 / (8D)$.

---

## 2. Cambered NACA airfoils

Why a 4-digit airfoil has a corner and a 5-digit one has not.

### 2.1 Problem statement

A cambered airfoil's surface lies a height $t(x)$ from the mean line $y(x)$, perpendicular to it, with
$x$ the distance behind the leading edge; all three over the chord. With $\theta = \arctan y'$ the
surface is

$$
\mathbf p = \bigl(x \mp t \sin\theta,\; y \pm t \cos\theta\bigr),
$$

the upper sign for the upper surface.

### 2.2 Derivation

Its derivative along $x$, with $\mathbf a = (\cos\theta, \sin\theta)$ along the line and
$\mathbf n = (-\sin\theta, \cos\theta)$ across it, is

$$
\mathbf p' = \Bigl(\frac{1}{\cos\theta} \mp t\,\theta'\Bigr) \mathbf a \pm t'\, \mathbf n, \qquad
\theta' = y'' \cos^2\theta .
$$

The 4-digit mean line is two parabolas that meet at maximum camber with the same height and slope and
different $y''$. So $\theta'$ steps there by $\Delta y''$, and with $\theta = 0$ the surface's
direction, whose angle to the line is $\pm\arctan\bigl(t' / (1 \mp t\,\theta')\bigr)$, steps by about

$$
\varphi \approx t\, t'\, \Delta y'' ,
$$

the same for both surfaces to this order. It is zero only where $t' = 0$, at the greatest thickness.
The 5-digit line's parts agree in $y''$ as well, and only $y'''$ steps, so its surfaces' curvature
steps and their direction does not.

### 2.3 Parameterization

For the 4-digit line of height $c$ at $m$, $y'' = -2c/m^2$ ahead and $-2c/(1 - m)^2$ behind, so

$$
\Delta y'' = 2 c \left(\frac{1}{m^2} - \frac{1}{(1 - m)^2}\right) .
$$

### 2.4 Bounds and degenerate cases

- $\Delta y'' = 0$ at $m = 1/2$, where the two parabolas are one.
- The surface turns back on itself where $t\,|\theta'| > 1$: the thickness is more than the mean
  line's radius of curvature. No smoothing mends such a shape.
- The corner of a NACA 2412 is $3 \times 10^{-4}$ rad, and that of a 2112, highest at a tenth of the
  chord, $3.7 \times 10^{-2}$ rad.

---

## References

| Reference | Relevance |
| --- | --- |
| I. H. Abbott and A. E. von Doenhoff, *Theory of Wing Sections*, Dover, 1959, chapter 6 | The NACA 4- and 5-digit mean lines, and the thickness laid perpendicular to them |
