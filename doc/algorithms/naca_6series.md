# NACA 6-Series Airfoils

The NACA 6-series airfoils were computed by mapping a circle to an airfoil, but only the resulting
ordinates were published, at about 25 places along the chord and a handful of thicknesses. This
document derives how the mapping is recovered from those ordinates, so that an airfoil of any
thickness can be drawn smoothly at any number of points, and gives the mean lines that camber it.

---

## 1. The thickness form

How a circle maps to a symmetric airfoil, and how the mapping is recovered.

### 1.1 From a circle to an airfoil

The mapping from a circle to a symmetric airfoil of given thickness.

#### Problem Statement

A symmetric airfoil's upper surface is given as points $(x, y)$, each a fraction of the chord, from
the leading edge $(0, 0)$ to the trailing edge $(1, 0)$. It is to be written as a function of one
angle $\varphi$ (rad) around a circle, $\varphi = 0$ at the leading edge and $\varphi = \pi$ at the
trailing edge.

#### Derivation

Let $X$ and $Y$ be the airfoil's coordinates from an origin near mid-chord, in units of a quarter
of the chord of a very thin airfoil. The Joukowski transformation $Z = \zeta + 1/\zeta$ takes a point
$\zeta$ of the plane to $Z = X + \mathrm{i} Y$, and it takes the unit circle to the flat line from $-2$ to $2$.
A curve close to the unit circle, $\zeta = -e^{\psi - \mathrm{i}\theta}$ with $\psi$ small and $\theta$ (rad) the
curve's angle from the leading edge, becomes

$$
X = -2 \cosh\psi \cos\theta, \qquad Y = 2 \sinh\psi \sin\theta .
$$

By Riemann's mapping theorem that curve is itself the image of a circle. On the curve, the angle
$\varphi$ of the circle's point differs from $\theta$ by a small amount $\varepsilon$ (rad):

$$
\theta = \varphi - \varepsilon(\varphi).
$$

The map from the circle to the curve is analytic outside the circle, and so is the logarithm of
$\zeta$ over the circle's point, whose real and imaginary parts are $\psi$ and $\pm\varepsilon$ apart from a
constant. An analytic function's parts on the circle are conjugate: their Fourier series have the
same coefficients. A symmetric airfoil's $\psi$ is even in $\varphi$, so

$$
\psi(\varphi) = \sum_{n=0}^{N} a_n \cos n\varphi, \qquad
\varepsilon(\varphi) = \sum_{n=1}^{N} a_n \sin n\varphi .
$$

The coefficients $a_n$ therefore hold the whole airfoil, apart from the rear of a 6A-series one
(§1.3). Its chord is $C$, measured between the
ends, where $\sin\theta = 0$:

$$
C = 2\cosh\psi(0) + 2\cosh\psi(\pi), \qquad
x = \frac{X + 2\cosh\psi(0)}{C}, \qquad y = \frac{Y}{C} .
$$

#### Parameterization

A 6-series **family**, such as the 64-, is one shape of mapping. Its thinner and thicker members
replace $\psi$ and $\varepsilon$ by $k\psi$ and $k\varepsilon$, with one factor $k$ for each thickness. The thickness over
the chord is

$$
\tau(k) = \max_\varphi \; \frac{4}{C(k)} \sinh\bigl(k\psi\bigr) \sin\bigl(\varphi - k\varepsilon\bigr),
$$

and $k$ is the solution of $\tau(k) = t$ for the thickness $t$ asked, found by Newton's method. The
coefficients are those of the family's 12 percent member, where $k = 1$.

The radii of the two ends follow from expanding $X$ and $Y$ about $\theta = 0$, which gives
$Y^2 = 2 r C\,(X + 2\cosh\psi)$ with

$$
r = \frac{2 \sinh^2\psi}{C \cosh\psi},
$$

a fraction of the chord, with $\psi$ taken at that end. A sharp trailing edge has $\psi(\pi) = 0$.

#### Bounds and Degenerate Cases

- **Thickness.** The mapping exists for any $t$ for which $\theta$ rises with $\varphi$, so that the surface does
  not fold. All eight families do from $t = 0$ to at least $0.35$; the published thicknesses run
  from $0.06$ to $0.21$.
- **The ends.** $x$ is level in $\varphi$ at both ends, so $\varphi$ cannot be solved from $x$ there. The two
  end points are placed exactly instead.

### 1.2 Recovering the mapping

Finding a family's coefficients from its published ordinates.

#### Problem Statement

Given the ordinates $y_{ij}$ at the stations $x_i$ of each published thickness $t_j$ of one family,
find the $a_n$, $n = 0, \dots, N$, whose airfoils pass closest to them. There are about 24 stations
and 5 to 8 thicknesses, rounded to $5 \times 10^{-6}$ of the chord and scattered by a few times $10^{-5}$.

#### Derivation

**A first estimate** is Theodorsen and Garrick's inverse mapping of one thickness. Setting
$\cosh(\psi - \mathrm{i}\theta) = \cosh\psi\cos\theta - \mathrm{i}\sinh\psi\sin\theta$ against the mapping gives, for each point,

$$
\psi - \mathrm{i}\theta = \cosh^{-1}\!\left(\frac{-X - \mathrm{i}Y}{2}\right).
$$

The origin needs $\psi(0)$, which follows from the leading edge's radius. Each $\varphi$ is then found by
repeating $\varphi \leftarrow \theta + \varepsilon(\varphi)$, with the $a_n$ refitted to the pairs $(\varphi, \psi)$ each time.

**The least squares.** The estimate is then corrected to minimize, over every station and thickness,

$$
\sum_{i,j} \left(\frac{y_{ij} - y(x_i; t_j)}{t_j}\right)^2 + \lambda \sum_n \bigl(n^3 a_n\bigr)^2 ,
$$

where $\lambda$ is dimensionless. The second sum is, apart from a constant factor, the integral of
$(\mathrm{d}^3\psi/\mathrm{d}\varphi^3)^2$, so it prefers the smoothest $\psi$ among those that fit. Each step needs the
change of $y$ with each $a_n$ at fixed $x$ and fixed thickness. At fixed $x$, a change $\delta a_n$ moves
the point's angle by $\delta\varphi$ with

$$
\frac{\partial x}{\partial a_n}\,\delta a_n + \frac{\partial x}{\partial \varphi}\,\delta\varphi = 0
\quad\Rightarrow\quad
\left.\frac{\partial y}{\partial a_n}\right|_x = \frac{\partial y}{\partial a_n}
 - \frac{\partial y}{\partial\varphi}\,\frac{\partial x / \partial a_n}{\partial x / \partial\varphi} .
$$

At fixed thickness the factor $k$ moves too. The height $y_m$ at the widest point is $t/2$ whatever
$a_n$ does, and $y$ is level there, so moving along the surface does not change it to first order:

$$
\frac{\mathrm{d}k}{\mathrm{d}a_n} = -\,\frac{\partial y_m / \partial a_n}{\partial y_m / \partial k},
\qquad
\left.\frac{\partial y}{\partial a_n}\right|_{x,t} = \left.\frac{\partial y}{\partial a_n}\right|_x
 + \left.\frac{\partial y}{\partial k}\right|_x \frac{\mathrm{d}k}{\mathrm{d}a_n} .
$$

The trailing edge, $\psi(\pi) = 0$ or the value its published radius gives, and $k = 1$ at the 12 percent
member are held as rows of large weight. The steps are Gauss–Newton's, halved where one would raise
the sum.

#### Parameterization

$N = 80$ and $\lambda = 10^{-6}$. Of the weights $10^{-3}$ to $10^{-7}$, that one best predicts ordinates left out of
the fit, taken over the eight families.

#### Bounds and Degenerate Cases

- **The published scatter.** The recovered airfoils miss the published ordinates by at most
  $1.1 \times 10^{-3}\,t$, which is $6.5 \times 10^{-5}$ of the chord at $t = 0.12$.
- **A lighter $\lambda$** follows the rounding of the ordinates and puts ripples between them.
- **A family published at one thickness,** the 67-, is recovered from 24 ordinates alone, and its
  other thicknesses are untested.
- **Leading-edge radius.** The published radii were not used: above $t = 0.15$ they are up to a
  quarter smaller than the radius of the published ordinates' own mapping.

### 1.3 The 6A-series' straight sides and round end

The rear of a 6A-series thickness form, which the recovered mapping does not hold.

#### Problem Statement

NACA describes the 6A-series' surfaces as straight from about $x = 0.8$ to the trailing edge, which is
rounded. The last ordinates published are at $x = 0.95$ and $x = 1$, the second being the height the
straight side would have there and not a point of the airfoil. Behind $x = 0.95$ no ordinate therefore
holds the mapping of §1.2, and it bulges off the straight side by up to $1.1 \times 10^{-3}$ of the chord.
Given the mapping's height $y(x)$, find the straight side and the round end that replace it, all
lengths being fractions of the chord.

#### Derivation

The side is the line through the form's own points at two places $x_a < x_b$, so its slope and its
height at $x = 1$ are

$$
m = \frac{y(x_b) - y(x_a)}{x_b - x_a}, \qquad y_1 = y(x_a) + m\,(1 - x_a).
$$

The round end is a circle of radius $r$. By symmetry its center is on the chord, and it ends at $x = 1$,
so its center is at $(1 - r,\, 0)$. It touches the side when its center is $r$ from that line:

$$
\frac{y_1 - m r}{\sqrt{1 + m^2}} = r
\quad\Rightarrow\quad
r = \frac{y_1}{\sqrt{1 + m^2} + m} .
$$

It touches at the place $r$ from the center along the side's normal, $(-m, 1)/\sqrt{1 + m^2}$:

$$
x_t = 1 - r - \frac{m r}{\sqrt{1 + m^2}} .
$$

#### Parameterization

The places are $x_a = 0.85$ and $x_b = 0.95$. The form is

$$
y(x) = \begin{cases}
\text{the mapping's} & x \le x_a \\
y(x_a) + m\,(x - x_a) & x_a < x \le x_t \\
\sqrt{r^2 - (x - 1 + r)^2} & x_t < x \le 1 .
\end{cases}
$$

#### Bounds and Degenerate Cases

- **Agreement with the published sides.** Behind $x = 0.95$ the form is within $3.4 \times 10^{-5}$ of the
  published straight sides at every published thickness, $0.06$ to $0.15$.
- **The join at $x_a$.** The height is continuous. The direction changes by up to $7 \times 10^{-4}$ rad within the
  published thicknesses, and by more beyond them: $3.5 \times 10^{-3}$ rad at $t = 0.24$ and $0.033$ rad at
  $t = 0.5$.
- **The radius** at $t = 0.12$ is $3.0 \times 10^{-4}$, where the published ones are $2.8 \times 10^{-4}$ and
  $2.9 \times 10^{-4}$.
- **The side must reach $x = 1$ above the chord,** $y_1 > 0$. It does at every thickness from $0.01$ to $0.5$.

---

## 2. The mean lines

The curve that a cambered 6-series airfoil's thickness is laid on.

### 2.1 Uniform load to $x = a$

The mean line whose lift is spread evenly from the leading edge to $x = a$ and then falls to zero.

#### Problem Statement

A thin airfoil's mean line $y_c(x)$, both over the chord, carries a load that is constant from $x = 0$ to
$x = a$, $0 \le a \le 1$, and falls in a straight line to $0$ at $x = 1$, with a total lift coefficient $c$
(dimensionless) at its design angle. Find $y_c$.

#### Derivation

The load per length is $p(x) = p_0$ up to $a$ and $p_0 (1-x)/(1-a)$ beyond, and its total fixes
$p_0 = 2c/(1 + a)$. In thin-airfoil theory the slope is the velocity the load induces at the chord,

$$
y_c'(x) = \text{const} + \frac{1}{4\pi} \int_0^1 \frac{p(s)}{s - x}\,\mathrm{d}s ,
$$

where the integral is its principal value. Integrating it twice, once for the slope and once for the height,
with $y_c = 0$ at both ends, gives, with $L(u) = \tfrac12 u^2 \ln|u| - \tfrac14 u^2$,

$$
y_c = \frac{c}{2\pi(a+1)} \left\{ \frac{L(a - x) - L(1 - x)}{1-a} - x\ln x + g - h x \right\},
$$

$$
g = \frac{-1}{1-a}\left[a^2\left(\tfrac12 \ln a - \tfrac14\right) + \tfrac14\right], \qquad
h = (1-a)\left(\tfrac12\ln(1-a) - \tfrac14\right) + g .
$$

The constants $g$ and $h$ are the two end conditions. With $L'(u) = u\ln|u|$, the slope is

$$
y_c' = \frac{c}{2\pi(a+1)} \left\{ \frac{(1-x)\ln(1-x) - (a-x)\ln|a-x|}{1-a} - \ln x - 1 - h \right\}.
$$

#### Parameterization

$a = 1$ is the limit of a load uniform over the whole chord:

$$
y_c = -\frac{c}{4\pi}\bigl[(1-x)\ln(1-x) + x\ln x\bigr], \qquad
y_c' = \frac{c}{4\pi}\bigl[\ln(1-x) - \ln x\bigr].
$$

The airfoil's surfaces lie half the thickness form's height $y_t$ either side of the line,
perpendicular to it:

$$
(x, y) = \left(x \mp \frac{y_t\, y_c'}{\sqrt{1 + y_c'^2}}, \;\; y_c \pm \frac{y_t}{\sqrt{1 + y_c'^2}}\right).
$$

#### Bounds and Degenerate Cases

- **The nose.** $y_c'$ is infinite at $x = 0$. The published airfoils take the slope there as its value
  at $x = 0.005$, and so is it taken for $x < 0.005$.
- **The trailing edge.** For $a = 1$ the slope is infinite at $x = 1$ too, where $y_t = 0$.

### 2.2 The 6A-series' modified line

The $a = 0.8$ line, straightened behind the point its slope reaches a fixed value.

#### Problem Statement

The 6A-series' thickness forms have straight sides from $x \approx 0.8$ back. A mean line that is
straight there too keeps a cambered section's sides straight.

#### Derivation

The published line is the $a = 0.8$ line times $0.97948$ as far as $x_s$, where its slope falls to
$-0.24521\,c$, and from there the straight line to the trailing edge with that slope:

$$
y_c(x) = 0.24521\,c\,(1 - x), \qquad x > x_s .
$$

#### Parameterization

The slope $-0.24521$ is the published table's. The factor is the one the program of NASA TM-4741
uses, and it gives the table's slopes ahead of $x_s$ within $1.3 \times 10^{-5}$ and its heights to their
last digit. $x_s = 0.87441$ solves $0.97948\,y_c'(x_s) = -0.24521\,c$, and does not depend on $c$.

#### Bounds and Degenerate Cases

The two parts share their slope at $x_s$ but not their height: the straight part is
$5.9 \times 10^{-4}\,c$ of the chord higher.

---

## References

| Reference | Relevance |
| --- | --- |
| T. Theodorsen and I. E. Garrick, *General Potential Theory of Arbitrary Wing Sections*, NACA Report 452, 1933 | The mapping of §1.1 and its inverse |
| I. H. Abbott, A. E. von Doenhoff and L. S. Stivers, *Summary of Airfoil Data*, NACA Report 824, 1945 | The 63- to 67- ordinates; the mean line of §2.1 |
| L. K. Loftin, *Theoretical and Experimental Data for a Number of NACA 6A-Series Airfoil Sections*, NACA Technical Note 1368, 1947, and Report 903, 1948 | The 6A- ordinates, their trailing-edge radii and the line of §2.2 |
| C. L. Ladson, C. W. Brooks, A. S. Hill and D. W. Sproles, *Computer Program To Obtain Ordinates for NACA Airfoils*, NASA TM-4741, 1996 | Scaling $\psi$ and $\varepsilon$ by one factor; §2.2's factor, as its program's 1997 test release holds it |
