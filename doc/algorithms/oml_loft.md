# OML Loft

The mathematics of lofting a body's outer surface through a sequence of cross-sections: why a loft
that joins points of equal curve parameter can add curvature, or even a sharp edge, that none of
its cross-sections contains, and how a surface built from exact cross-sections is made free of
that defect and symmetric about given mirror planes. The constraint throughout is that the
surface's curvature must stay below what its cross-sections and its prescribed lengthwise shape
imply, because a part with a wall of thickness $t$ is made by offsetting the surface inward by
$t$, and that offset does not exist where the surface's radius of curvature falls below $t$.

---

## 1. Skinned surfaces

How a surface lofted through cross-sections is parameterized, and what its sections are made of.

### 1.1 A skinned surface's sections are linear combinations of the cross-sections

#### Problem Statement

A body is described by $m+1$ **cross-sections**, plane curves $\mathbf{C}_i(v)$, $i = 0, \dots, m$,
each lying in a plane perpendicular to the body's axis at the axial position $x_i$ (m), with
$x_0 < x_1 < \dots < x_m$. Each is parameterized by $v \in [0, 1]$ and returns a point in m. A
**skinned surface** $\mathbf{S}(u, v)$ (m) passes through every cross-section:

$$
\mathbf{S}(u_i, v) = \mathbf{C}_i(v), \qquad i = 0, \dots, m,
$$

where $u \in [0, 1]$ is the lengthwise parameter and $u_i$ its value at cross-section $i$.
Between cross-sections the surface's lengthwise shape is prescribed by Hermite data at each
cross-section: a **tangent field** $\mathbf{D}_i(v) = \partial \mathbf{S} / \partial u\,(u_i, v)$
(m) and, where curvature continuity is required, a **second-derivative field**
$\mathbf{E}_i(v) = \partial^2 \mathbf{S} / \partial u^2\,(u_i, v)$ (m). How a tool derives these
fields from its controls (an angle and a strength per side of the section, for instance) does not
matter below, provided each is a curve in $v$ evaluated at the same $v$ as $\mathbf{C}_i$.

The question is what a section of the surface between two cross-sections is made of.

#### Derivation

On the span $u \in [u_i, u_{i+1}]$, let $\tau = (u - u_i)/(u_{i+1} - u_i) \in [0, 1]$ and
$\Delta u_i = u_{i+1} - u_i$. Interpolating position, first and second derivative at both ends is
the quintic Hermite problem, whose solution is

$$
\mathbf{S}(u, v) = \sum_{e \in \{i, i+1\}} \Big[ H^{(0)}_e(\tau)\,\mathbf{C}_e(v)
 + \Delta u_i\, H^{(1)}_e(\tau)\,\mathbf{D}_e(v)
 + \Delta u_i^2\, H^{(2)}_e(\tau)\,\mathbf{E}_e(v) \Big],
$$

where the six $H$ are the quintic Hermite basis polynomials, each equal to 1 in its own value or
derivative at its own end and 0 in the other five conditions. Where only tangent continuity is
required, the $\mathbf{E}$ terms are dropped and the basis is the cubic Hermite one. Either way,
**at fixed $u$ the section is**

$$
\mathbf{S}(u, \cdot) = \sum_{k} \alpha_k(u)\, \mathbf{F}_k(\cdot),
\qquad \mathbf{F}_k \in \{\mathbf{C}_e, \mathbf{D}_e, \mathbf{E}_e\},
$$

a linear combination, with coefficients that depend only on $u$, of curves in $v$. The point of
the section at parameter $v$ is formed from the points of the cross-sections, and of their
derivative fields, **at the same $v$**. A tensor-product B-spline surface has the same property
whatever its construction, since $\mathbf{S}(u, v) = \sum_j N_j(u) \mathbf{Q}_j(v)$ with
$\mathbf{Q}_j(v) = \sum_k M_k(v) \mathbf{P}_{jk}$, where $N_j$, $M_k$ are B-spline basis functions
and $\mathbf{P}_{jk}$ (m) the control points.

#### Parameterization

The correspondence between cross-sections is therefore fixed by their parameterizations, not by
their geometry: the point at $v$ on one cross-section is joined to the point at $v$ on every
other. For two cross-sections of different shapes, which points are joined is decided by how each
was parameterized, which is a property of how it was constructed and not of the shape it traces.

#### Bounds and Degenerate Cases

- A **point** cross-section, $\mathbf{C}_i(v) = \mathbf{p}$ for all $v$, has zero parameter speed;
  the surface's normal is undefined there, and the sections near it are dominated by the
  $\mathbf{D}_i$ term. The analysis of §2 applies to every span whose two cross-sections both have
  nonzero speed.
- The construction requires $\Delta u_i > 0$, that is, distinct axial positions.

---

## 2. Curvature of a section between cross-sections

What the equal-parameter correspondence does to a section's curvature.

### 2.1 A blend of two curves

#### Problem Statement

Take the simplest section of §1.1, two plane curves combined with weights $1 - w$ and $w$,
$w \in [0, 1]$ dimensionless:

$$
\mathbf{B}(v) = (1 - w)\,\mathbf{A}(v) + w\,\mathbf{K}(v).
$$

Write each curve's derivative as its **parameter speed** times its unit tangent,
$\mathbf{A}'(v) = a(v)\,\hat{\mathbf{T}}_A(v)$ and $\mathbf{K}'(v) = b(v)\,\hat{\mathbf{T}}_K(v)$, with
$a, b$ in m per unit parameter, and let $\kappa_A$, $\kappa_K$ (m⁻¹) be their curvatures,
$\hat{\mathbf{N}}_A$, $\hat{\mathbf{N}}_K$ their unit normals, and $\varphi(v)$ (rad) the angle
from $\hat{\mathbf{T}}_A$ to $\hat{\mathbf{T}}_K$ at the same $v$. The question is the curvature
$\kappa_B$ (m⁻¹) of the blend, and when it exceeds
$\kappa_{\max} = \max(\max_v \kappa_A, \max_v \kappa_K)$.

#### Derivation

Differentiating a curve written as speed times tangent, with the Frenet relation
$\hat{\mathbf{T}}' = (\text{speed})\,\kappa\,\hat{\mathbf{N}}$:

$$
\mathbf{A}'' = a'\,\hat{\mathbf{T}}_A + a^2 \kappa_A\,\hat{\mathbf{N}}_A,
\qquad
\mathbf{K}'' = b'\,\hat{\mathbf{T}}_K + b^2 \kappa_K\,\hat{\mathbf{N}}_K.
$$

The first term of each is the **tangential acceleration**, a property of the parameterization
alone; the second is the geometric one. For a single curve the tangential term contributes
nothing to curvature, since

$$
\kappa = \frac{\lvert \mathbf{C}' \times \mathbf{C}'' \rvert}{\lvert \mathbf{C}' \rvert^{3}}
$$

and $\hat{\mathbf{T}} \times \hat{\mathbf{T}} = \mathbf{0}$. For the blend,

$$
\mathbf{B}' = (1 - w)\,a\,\hat{\mathbf{T}}_A + w\,b\,\hat{\mathbf{T}}_K,
\qquad
\mathbf{B}'' = (1 - w)\big(a'\,\hat{\mathbf{T}}_A + a^2\kappa_A\hat{\mathbf{N}}_A\big)
 + w\big(b'\,\hat{\mathbf{T}}_K + b^2\kappa_K\hat{\mathbf{N}}_K\big).
$$

In the cross product $\mathbf{B}' \times \mathbf{B}''$, each tangential term survives through the
*other* curve's tangent. With the scalar cross product of plane vectors and
$\hat{\mathbf{T}}_A \times \hat{\mathbf{T}}_K = \sin\varphi$:

$$
\mathbf{B}' \times \mathbf{B}'' =
\underbrace{(1-w)^2 a^3 \kappa_A + w^2 b^3 \kappa_K
 + w(1-w)\big(a b^2 \kappa_K \cos\varphi + a^2 b\, \kappa_A \cos\varphi\big)}_{\text{geometric}}
\; + \; \underbrace{w(1-w)\,\big(a\,b' - b\,a'\big)\sin\varphi}_{\text{parameterization}} .
$$

(The geometric part uses $\hat{\mathbf{T}}_A \times \hat{\mathbf{N}}_K = \cos\varphi$ and
$\hat{\mathbf{T}}_K \times \hat{\mathbf{N}}_A = \cos\varphi$, for unit normals turned $+90°$
from their tangents.) So the blend's curvature is

$$
\kappa_B = \frac{\Big\lvert G + w(1-w)\,(a\,b' - b\,a')\sin\varphi \Big\rvert}
 {\big\lvert (1 - w)\,a\,\hat{\mathbf{T}}_A + w\,b\,\hat{\mathbf{T}}_K \big\rvert^{3}},
$$

with $G$ the geometric part. **The second term is curvature that neither curve contains.** It is
nonzero wherever the two tangents at the same parameter differ ($\sin\varphi \ne 0$) and the
curves' speeds change at different rates ($a\,b' \ne b\,a'$). It vanishes at the cross-sections
themselves ($w = 0$ or $1$) and is largest near $w = 1/2$, through the factor $w(1-w)$.

**A step in speed makes a corner.** If one curve's speed jumps at a parameter $v_j$, from $b_-$ to
$b_+$, while its tangent is continuous (the curve is smooth, its parameterization only
continuous), and the other curve is smooth there, the blend's derivative jumps from
$\mathbf{B}'_- = (1-w)a\hat{\mathbf{T}}_A + w b_- \hat{\mathbf{T}}_K$ to
$\mathbf{B}'_+ = (1-w)a\hat{\mathbf{T}}_A + w b_+ \hat{\mathbf{T}}_K$. These are parallel only if
$\sin\varphi = 0$, so otherwise the section has a tangent discontinuity, a sharp edge, of angle
$\gamma$ (rad):

$$
\sin\gamma = \frac{\lvert \mathbf{B}'_- \times \mathbf{B}'_+ \rvert}{\lvert \mathbf{B}'_- \rvert\,\lvert \mathbf{B}'_+ \rvert}
 = \frac{w(1-w)\,a\,(b_+ - b_-)\,\lvert\sin\varphi\rvert}{\lvert \mathbf{B}'_- \rvert\,\lvert \mathbf{B}'_+ \rvert}.
$$

**A bound when neither speed changes.** If $a' = b' = 0$, only $G$ remains. Using
$\lvert \mathbf{B}'' \rvert \le (1-w)a^2\kappa_A + w b^2\kappa_K$ and, for two vectors at angle
$\varphi$, $\lvert \mathbf{B}' \rvert \ge \big((1-w)a + wb\big)\cos(\varphi/2)$:

$$
\kappa_B \le \frac{\lvert \mathbf{B}'' \rvert}{\lvert \mathbf{B}' \rvert^{2}}
 \le \kappa_{\max}\,\frac{(1-w)\,a^2 + w\,b^2}{\big((1-w)\,a + w\,b\big)^2 \cos^2(\varphi/2)}.
$$

The factor is at least 1, by the Cauchy–Schwarz inequality, and equals 1 only for $a = b$ and
$\varphi = 0$. With equal speeds and aligned tangents, the blend never exceeds the sharper curve.

#### Parameterization

The two sources of excess curvature, and what removes each:

| Source | Term | Removed by |
| --- | --- | --- |
| Tangents misaligned at equal parameter | $\sin\varphi$ | Corresponding features at equal parameter, so tangents agree where curvature changes |
| Speeds changing at different rates | $a\,b' - b\,a'$ | Parameter speed proportional to arc length within corresponding segments, $a' = b' = 0$ |
| A step in one curve's speed | $b_+ - b_-$ | A parameterization with continuous speed at every joint |

**Worked example.** A quarter of a circle of radius 0.05 m, parameterized by angle, blended with a
quarter of a 0.1 m × 0.1 m rounded rectangle with 0.01 m corners, whose corner has curvature
100 m⁻¹. Measured numerically, by the maximum curvature of $\mathbf{B}$ over $v$:

| Rectangle's parameterization | $w = 0.25$ | $w = 0.5$ | $w = 0.75$ |
| --- | --- | --- | --- |
| Proportional to arc length | 47 m⁻¹ | 73 m⁻¹ | 91 m⁻¹ |
| Each of its three segments given one third of $v$ | sharp edge | sharp edge, $\gamma$ = 7.03° | sharp edge |
| Its corner given 10 % of $v$ | sharp edge | sharp edge | sharp edge |

With arc-length speed, the blend stays below the corner's 100 m⁻¹, as the bound requires. With a
speed that steps at the segment joints, the blend has an edge at each joint; at $w = 1/2$ at the
first joint, the formula above gives $\gamma$ = 7.03°, equal to the direct computation. A
parameterization whose speed changes continuously but steeply produces the smooth form of the same
defect: a narrow ridge of high curvature where the speed changes, peaking between the
cross-sections.

#### Bounds and Degenerate Cases

- The analysis applies wherever $\lvert \mathbf{B}' \rvert > 0$. If
  $(1-w)a\hat{\mathbf{T}}_A = -w b \hat{\mathbf{T}}_K$ the section's speed vanishes and its
  curvature is undefined; this needs $\varphi = \pi$, tangents opposed at equal parameter, which
  only a correspondence that reverses one curve's direction produces.
- The bound with $a' = b' = 0$ is unattainable for a circular arc built exactly, whose speed
  cannot be constant (§3.1); its $a'$ is small and known in closed form, so the excess term is
  bounded rather than zero.
- A wall of thickness $t$ (m) can be offset inward from the surface only where every section's
  convex curvature satisfies $\kappa_B < 1/t$; at $t$ = 0.6 × 10⁻³ m that is 1667 m⁻¹. A sharp edge
  violates it at every $t$ > 0.

---

## 3. Exact cross-sections

How the cross-sections' arcs are represented exactly, and how their parameterization is controlled.

### 3.1 A circular arc as a rational quadratic

#### Problem Statement

A circular arc of radius $r$ (m) turning through an angle $\theta \in (0, \pi)$ (rad) must be
represented exactly by a curve that a B-spline surface can carry, with control over its
parameter speed at its two ends, so that a cross-section's arcs and straight sides join with
continuous speed (§2.1).

#### Derivation

No polynomial curve has constant nonzero curvature, so the arc needs a rational form. The
rational quadratic Bézier curve with control points $\mathbf{P}_0$, $\mathbf{P}_1$, $\mathbf{P}_2$
(m) and positive weights $w_0$, $w_1$, $w_2$ (dimensionless) is

$$
\mathbf{C}(t) = \frac{(1-t)^2 w_0\mathbf{P}_0 + 2t(1-t)\, w_1\mathbf{P}_1 + t^2 w_2\mathbf{P}_2}
 {(1-t)^2 w_0 + 2t(1-t)\, w_1 + t^2 w_2}, \qquad t \in [0, 1].
$$

It is a conic, and it is the arc exactly when $\mathbf{P}_0$ and $\mathbf{P}_2$ are the arc's
ends, $\mathbf{P}_1$ is the intersection of the end tangents, and
$w_1/\sqrt{w_0 w_2} = \cos(\theta/2)$. For the quarter circle, $\theta = \pi/2$,
$\mathbf{P}_0 = (r, 0)$, $\mathbf{P}_1 = (r, r)$, $\mathbf{P}_2 = (0, r)$, and weights
$(1, \tfrac{\sqrt{2}}{2}, 1)$.

Its end derivatives follow from the quotient rule at $t = 0$ and $t = 1$:

$$
\mathbf{C}'(0) = 2\,\frac{w_1}{w_0}\,(\mathbf{P}_1 - \mathbf{P}_0),
\qquad
\mathbf{C}'(1) = 2\,\frac{w_1}{w_2}\,(\mathbf{P}_2 - \mathbf{P}_1).
$$

For the quarter circle both have length $\sqrt{2}\,r$. At $t = 1/2$ the denominator's derivative
vanishes by symmetry, so $\mathbf{C}'(1/2)$ is the numerator's derivative,
$\mathbf{P}_2 - \mathbf{P}_0$, divided by the denominator, $(1 + w_1)/2$:

$$
\lvert \mathbf{C}'(1/2) \rvert = \frac{2\sqrt{2}\,r}{1 + w_1} = \frac{4\,r}{1 + \sqrt{2}} \approx 1.657\,r .
$$

So the speed varies along the arc, by a ratio $(1 + w_1)/2 = 0.854$ from end to middle, and its
rate of change peaks at the ends, at $2(\sqrt{2} - 1)\,r \approx 0.828\,r$ per unit parameter
(found by differentiating the speed in closed form).

**Setting the end speeds.** Substituting $t = \rho s/\big((1-s) + \rho s\big)$, $\rho > 0$, maps
$[0, 1]$ to itself and keeps the curve a rational quadratic, with weights
$(w_0, \rho w_1, \rho^2 w_2)$ up to a common factor. Its derivative is

$$
\frac{\mathrm{d}t}{\mathrm{d}s} = \frac{\rho}{\big((1-s) + \rho s\big)^2},
$$

which is $\rho$ at $s = 0$ and $1/\rho$ at $s = 1$, so

$$
\lvert \mathbf{C}'(0) \rvert \to \rho\,\lvert \mathbf{C}'(0) \rvert,
\qquad
\lvert \mathbf{C}'(1) \rvert \to \rho^{-1}\,\lvert \mathbf{C}'(1) \rvert .
$$

Assigning the arc a parameter interval of length $\Delta$ (dimensionless) within the section
divides both by $\Delta$. The two numbers $\rho$ and $\Delta$ therefore set the two end speeds to
any positive values, in particular to the speeds of the straight sides the arc joins, which makes
the section's speed continuous at every joint.

#### Parameterization

For an arc of radius $r$ joining straight sides parameterized at speed $\sigma$ (m per unit
parameter) on both sides, with the arc symmetric ($\rho = 1$):

$$
\Delta = \frac{2\,w_1\,\lvert \mathbf{P}_1 - \mathbf{P}_0 \rvert}{\sigma}
 = \frac{2\,r\tan(\theta/2)\cos(\theta/2)}{\sigma}
 = \frac{2\,r\sin(\theta/2)}{\sigma}.
$$

For a quarter circle, $\Delta = \sqrt{2}\,r/\sigma$. Against arc length, which would give
$\Delta = r\theta/\sigma = 1.571\,r/\sigma$, the arc receives 10 % less parameter than its
length.

#### Bounds and Degenerate Cases

- One rational quadratic serves for $\theta < \pi$; at $\theta \to \pi$ the end tangents become
  parallel, $\mathbf{P}_1$ goes to infinity and $w_1 \to 0$. Arcs of $\pi/2$ or less are used,
  which every cross-section built from quarter arcs satisfies.
- A rational curve with nonconstant weights cannot be parameterized proportional to arc length,
  so the excess term of §2.1 is bounded by $a'$ up to $0.828\,r$ per unit parameter, not zero.
- Weights must stay positive; $\rho$ and $\Delta$ are positive by construction.

---

## 4. Compatible cross-sections

How cross-sections of different types are given the same structure, so that the surface through
them can be built from them exactly.

### 4.1 Common degree, common knots, corresponding features

#### Problem Statement

Each cross-section $\mathbf{C}_i$ is a rational B-spline curve of degree $p_i$ with knot vector
$\mathbf{U}_i$ and control points with weights. A tensor-product surface through all of them
needs every cross-section in **one** degree $p$ and **one** knot vector $\mathbf{U}$, with the
same number of control points. Making them so must not change any cross-section's shape, and must
place **corresponding features at equal parameter**: a corner on one cross-section at the same
$v$ as the corresponding corner on the next, so that §2.1's $\varphi$ is small where curvature
changes.

#### Derivation

**Degree elevation.** A rational Bézier segment of degree $p$ with homogeneous control points
$\mathbf{P}^w_k = (w_k\mathbf{P}_k, w_k)$ is the same curve at degree $p + 1$, with

$$
\mathbf{Q}^w_k = \frac{k}{p+1}\,\mathbf{P}^w_{k-1} + \Big(1 - \frac{k}{p+1}\Big)\mathbf{P}^w_k,
\qquad k = 0, \dots, p + 1,
$$

applied in homogeneous coordinates, so that weights are elevated with the points.

**Knot insertion.** Inserting a knot $\bar{v} \in [v_l, v_{l+1})$ into a curve of degree $p$
replaces control points $l - p + 1$ to $l$ by

$$
\mathbf{Q}^w_k = \alpha_k\,\mathbf{P}^w_k + (1 - \alpha_k)\,\mathbf{P}^w_{k-1},
\qquad
\alpha_k = \frac{\bar{v} - v_k}{v_{k+p} - v_k},
$$

again leaving the curve unchanged. Inserting into every cross-section the union of all their
knots gives every one the same knot vector.

**Correspondence.** Knot insertion makes the knot vectors equal but does not move any feature.
Correspondence is set before it: each cross-section is divided into the same sequence of segments
(side, transition, arc, transition, side, and so on), and each segment is assigned the same
parameter interval on every cross-section. Where one cross-section lacks a segment the others
have, such as a circle against a rounded rectangle, the circle is written in the rectangle's
form with its straight sides of zero length. A circle of diameter $d$ (m) is the rounded
rectangle of width and height $d$ and corner radius $d/2$, whose sides have length
$d - 2\cdot(d/2) = 0$. Its quarter arcs are then exactly the circle's, and every cross-section
has four corners at the same parameters.

#### Parameterization

With $n_s$ segments per cross-section, segment $q$ assigned the interval $[v_q, v_{q+1}]$ on every
cross-section, and each segment of degree at most $p$ after elevation, the common knot vector has
interior knots of multiplicity $p$ at each $v_q$ (so that each segment is independent) and the
surface has $n_s\,p + 1$ control points per cross-section. A zero-length segment carries a nonzero
parameter interval with coincident control points, and so zero speed; its interval is chosen
small, and §4.1's bounds apply to it.

#### Bounds and Degenerate Cases

- A zero-length segment has zero speed, so it is a step in speed of the kind §2.1 shows makes an
  edge in any blend where the tangents at that parameter differ. Its interval must therefore be
  chosen with that, or the segment removed from every cross-section where all have it at zero
  length.
- Knot multiplicity $p$ at a joint allows a tangent or curvature discontinuity in the surface
  across that parameter line; the surface is as smooth there as the cross-sections' own joints
  and the lengthwise interpolation make it, and no smoother.
- Degree elevation and knot insertion only add control points; the shape is unchanged to
  rounding.

### 4.2 The surface through compatible cross-sections

#### Problem Statement

Given compatible cross-sections (§4.1), with homogeneous control points $\mathbf{P}^w_{i,k}$ for
cross-section $i$ and index $k$, and Hermite data at each cross-section, build the surface.

#### Derivation

Because every cross-section shares the basis $R_k(v)$, the surface is

$$
\mathbf{S}^w(u, v) = \sum_k R_k(v)\,\mathbf{Q}^w_k(u),
$$

where each **lengthwise control curve** $\mathbf{Q}^w_k(u)$ interpolates the cross-sections'
$k$-th control points, $\mathbf{Q}^w_k(u_i) = \mathbf{P}^w_{i,k}$, with derivative data at each
$u_i$ taken as the $k$-th control point of the derivative field written in the same basis. Each
$\mathbf{Q}^w_k$ is solved by the Hermite interpolation of §1.1 applied to control points instead
of curves. The surface's sections are then linear combinations of cross-sections whose
corresponding features share their parameters, so §2.1's misalignment term is small wherever
curvature changes.

#### Parameterization

The lengthwise degree is 3 where tangent continuity is required across a cross-section and 5
where curvature continuity is, matching the Hermite conditions of §1.1. Interpolating in
homogeneous coordinates keeps the surface rational; interpolating the weights linearly across a
span changes the surface between cross-sections but not at them.

#### Bounds and Degenerate Cases

- Interpolating weights between cross-sections whose arcs have different weights makes the
  sections between them rational curves that are not circular arcs. Their curvature lies between
  those of neighboring cross-sections only to the extent of §2.1's bound.
- A point cross-section is a degenerate compatible curve, all of whose control points coincide; the
  surface closes there with a normal defined only by the limit of its neighbors.

---

## 5. Mirror planes

When a surface built in one symmetry cell and reflected across the cell's planes is smooth across
them.

### 5.1 Meeting a mirror plane square

#### Problem Statement

A plane through the origin has unit normal $\mathbf{n}$ (dimensionless); reflection across it is

$$
\mathbf{M} = \mathbf{I} - 2\,\mathbf{n}\mathbf{n}^{\mathsf{T}}.
$$

A cell's section $\mathbf{C}(v)$ (m) ends on the plane at $v = v_p$, with
$\mathbf{n}\cdot\mathbf{C}(v_p) = 0$, and is continued by its reflection,
$\tilde{\mathbf{C}}(v) = \mathbf{M}\,\mathbf{C}(2v_p - v)$. The question is under what condition the
continued curve is tangent- and curvature-continuous at the plane.

#### Derivation

At $v = v_p$, by the chain rule,

$$
\tilde{\mathbf{C}}'(v_p) = -\mathbf{M}\,\mathbf{C}'(v_p),
\qquad
\tilde{\mathbf{C}}''(v_p) = \mathbf{M}\,\mathbf{C}''(v_p).
$$

Split each vector into its part along $\mathbf{n}$ and its part in the plane,
$\mathbf{x} = (\mathbf{n}\cdot\mathbf{x})\,\mathbf{n} + \mathbf{x}_\parallel$; then
$\mathbf{M}\mathbf{x} = -(\mathbf{n}\cdot\mathbf{x})\,\mathbf{n} + \mathbf{x}_\parallel$.

**Tangent.** $\tilde{\mathbf{C}}' = (\mathbf{n}\cdot\mathbf{C}')\,\mathbf{n} - \mathbf{C}'_\parallel$,
which equals $\mathbf{C}'$ if and only if $\mathbf{C}'_\parallel = \mathbf{0}$: **the curve must meet
the plane square**, its tangent along $\mathbf{n}$. Otherwise the joint has a corner of angle
$2\beta$, where $\beta$ (rad) is the tangent's angle off $\mathbf{n}$.

**Curvature.** When the curve meets square, $\mathbf{C}' = c\,\mathbf{n}$ with speed $c$ (m per unit
parameter), the unit normal is in the plane, and the curvature is
$\kappa = \lvert \mathbf{C}''_\parallel \rvert / c^2$. Reflection keeps $\mathbf{C}''_\parallel$ and
reverses only $(\mathbf{n}\cdot\mathbf{C}'')$, the tangential acceleration. So **the curvature is
equal on both sides, with no condition beyond squareness**; only the parameter's acceleration
steps, which is not geometric.

**Rate of curvature change.** Reflection maps arc length $s$ to $-s$, so
$\tilde\kappa(s) = \kappa(-s)$ and $\mathrm{d}\tilde\kappa/\mathrm{d}s = -\mathrm{d}\kappa/\mathrm{d}s$
at the plane. That is continuous only where $\mathrm{d}\kappa/\mathrm{d}s = 0$ at the plane.

The same holds for the surface: if it meets the plane square, its normal lies in the plane along
the boundary, and each section and each lengthwise curve across the plane is tangent- and
curvature-continuous.

#### Parameterization

The construction's conditions at each mirror plane, for every section ending on it:

$$
\mathbf{n}\cdot\mathbf{C}(v_p) = 0,
\qquad
\mathbf{C}'(v_p) - (\mathbf{n}\cdot\mathbf{C}'(v_p))\,\mathbf{n} = \mathbf{0}.
$$

For a B-spline section with end control points $\mathbf{P}_0$, $\mathbf{P}_1$, the end tangent is
along $\mathbf{P}_1 - \mathbf{P}_0$, so the second condition is $\mathbf{P}_1 - \mathbf{P}_0$
parallel to $\mathbf{n}$, a linear condition on two control points. A circular arc centered on
the plane, or a straight side perpendicular to it, meets it.

#### Bounds and Degenerate Cases

- A tangent tilted by $\beta$ makes a corner of $2\beta$; at $\beta$ = 10⁻¹¹ rad the corner is
  negligible for offsetting, but it is a defect to be measured, not assumed absent.
- Continuity of $\mathrm{d}\kappa/\mathrm{d}s$ (geometric continuity of order 3) is not given by
  reflection, and holds only where the curvature is stationary at the plane.
- A cell whose section crosses its plane instead of ending on it is not a symmetry cell; the
  conditions above presuppose that the section lies on one side of each plane.

---

## References

| Reference | Relevance |
| --- | --- |
| L. Piegl and W. Tiller, *The NURBS Book*, 2nd ed., Springer, 1997 | Rational Bézier and B-spline curves; conic arcs and their weights (ch. 7); degree elevation and knot insertion (ch. 5); skinning (ch. 10) |
| G. Farin, *Curves and Surfaces for CAGD: A Practical Guide*, 5th ed., Morgan Kaufmann, 2002 | Rational reparameterization and its effect on weights; geometric continuity |
| J. Hoschek and D. Lasser, *Fundamentals of Computer Aided Geometric Design*, A K Peters, 1993 | Hermite interpolation and lofted surfaces |
| M. P. do Carmo, *Differential Geometry of Curves and Surfaces*, Prentice-Hall, 1976 | Frenet relations and the curvature of plane curves |
