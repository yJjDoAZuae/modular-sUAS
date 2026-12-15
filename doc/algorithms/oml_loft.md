# OML Loft

The mathematics of lofting a body's outer surface through a sequence of cross-sections: why a loft
that joins points of equal curve parameter can add curvature, or even a sharp edge, that none of
its cross-sections contains, and how a surface built from exact cross-sections is made free of
that defect and symmetric about given mirror planes. The constraint throughout is that the
surface's curvature must stay below what its cross-sections and its prescribed lengthwise shape
imply, because a part with a wall of thickness $\eta$ (m) is made by offsetting the surface inward
by $\eta$, and that offset does not exist where the surface's radius of curvature falls below
$\eta$.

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
The lengthwise parameter comes first, as the longitudinal axis comes first among an aircraft's
body axes, and $v$ runs around the body. OpenVSP's surface takes the same order (its $u$ along the
body and $w$ around), and so do the patches built here. Texts on skinning, and FreeCAD's own loft,
put the cross-section's direction first instead; the two orders describe the same surface with
$u$ and $v$ exchanged. A cross-section's own parameter, where it is needed apart from the surface,
is $t$: for a whole cross-section it is OpenVSP's section parameter, $t \in [0, 4)$, and a single
piece of a cross-section (§3) has its own $t \in [0, 1]$.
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
- A wall of thickness $\eta$ (m) can be offset inward from the surface only where every section's
  convex curvature satisfies $\kappa_B < 1/\eta$; at $\eta$ = 0.6 × 10⁻³ m that is 1667 m⁻¹. A sharp edge
  violates it at every $\eta$ > 0.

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
- With one parameter interval common to two cross-sections, $\rho$ and $\Delta$ cannot match both
  cross-sections' end speeds at once: $\Delta$ is shared, and $\rho$ sets only the ratio of an
  arc's two end speeds. §3.2 makes each cross-section's speed continuous with a reparameterization
  of its own.

### 3.2 Making a station's parameter speed continuous at its joints

#### Problem Statement

A cross-section is a closed chain of $n$ pieces $\mathbf{C}_k(t)$, $t \in [0, 1]$, $k = 0, \dots,
n - 1$, each its own exact form: a straight line of length $L_k$ (m) at constant speed, or the
symmetric rational quadratic of §3.1 for an arc of radius $r_k$ (m) turning $\theta_k$ (rad), of
length $L_k = r_k\theta_k$. Neighboring pieces meet with a common tangent direction. Each piece
receives a parameter interval of length $\Delta_k > 0$ (dimensionless), $\sum_k \Delta_k = 1$,
which a loft requires to be the same on both cross-sections it joins (§4.1), so the cross-section's
parameter $v \in [0, 1)$ runs over piece $k$ as $f = (v - v_k)/\Delta_k \in [0, 1]$. The problem is
to reparameterize the pieces so that the cross-section's parameter speed $\lvert \mathrm{d}\mathbf{C}
/\mathrm{d}v \rvert$ (m per unit parameter) is continuous at every joint, keeping every piece rational
and its shape unchanged.

Some pieces are **fixed**: they keep their own parameter, unreparameterized. A rounded rectangle's
corner arcs, and the middle arc of each quarter of a circle cut in a neighbor's proportions (§4.1),
are fixed, because any field written in a piece's own parameter is multiplied in degree by a
reparameterization, and the corners are where a field changes. The other pieces, the half sides,
are **free**. Every joint lies between a fixed piece and a free one, or between two free ones at a
side midpoint.

#### Derivation

**The pieces' own end speeds.** A line has speed $L_k$ per unit $t$ throughout. By §3.1 the
symmetric arc's end speed is $2 w_1 \lvert \mathbf{P}_1 - \mathbf{P}_0 \rvert = 2 r_k
\cos(\theta_k/2)\tan(\theta_k/2) = 2 r_k \sin(\theta_k/2)$ at both ends. Both are $L_k e_k$, with the
end speed factor

$$
e_k = 1 \ \text{(line)}, \qquad e_k = \frac{\sin(\theta_k/2)}{\theta_k/2} \ \text{(arc)} .
$$

In $v$, without reparameterization, piece $k$ therefore leaves and reaches its joints at speed

$$
\sigma_k = \frac{L_k\, e_k}{\Delta_k} .
$$

**A monotone polynomial reparameterization.** Compose each free piece with a polynomial
$t = r_k(f)$ for which $r_k(0) = 0$, $r_k(1) = 1$, $r_k'(0) = \alpha_k$ and $r_k'(1) = \beta_k$
(dimensionless). A fixed piece has $r_k(f) = f$, so $\alpha_k = \beta_k = 1$. The least such
polynomial is the cubic, whose Bernstein coefficients on $[0, 1]$ are

$$
\left(0,\ \frac{\alpha_k}{3},\ 1 - \frac{\beta_k}{3},\ 1\right),
$$

since a Bézier curve of degree $j$ has end derivatives $j$ times its end legs. Where a slope
exceeds 3 the cubic is not monotone (see Bounds), and a polynomial of higher degree $j$ is used,
with coefficients

$$
\left(0,\ \frac{\alpha_k}{j},\ \dots,\ 1 - \frac{\beta_k}{j},\ 1\right),
$$

the $j - 1$ inner ones spaced evenly from $\alpha_k/j$ to $1 - \beta_k/j$. By the chain rule the
piece's end speeds in $v$ become $\sigma_k\alpha_k$ at its start and $\sigma_k\beta_k$ at its end.

**A rational-linear reparameterization of a fixed piece.** A fixed piece can still have its end
speeds set without raising its degree. Compose it with

$$
t = \frac{\mu f}{(1 - f) + \mu f}, \qquad \mu > 0 \ \text{(dimensionless)},
$$

which maps $[0, 1]$ onto itself increasingly for every $\mu > 0$. Substituting into the Bernstein
basis of degree $p$,

$$
B_{i}^{p}(t) = \binom{p}{i} \frac{(\mu f)^i (1 - f)^{p - i}}{\big((1 - f) + \mu f\big)^p}
= \frac{\mu^i B_{i}^{p}(f)}{\big((1 - f) + \mu f\big)^p},
$$

so a rational Bézier piece with homogeneous control points $\mathbf{P}^w_i$ becomes the same curve
in $f$ with control points $\mu^i\mathbf{P}^w_i$: the common factor cancels between numerator and
weight. Only the weights change. Differentiating $t(f)$ gives $t'(0) = \mu$ and $t'(1) = 1/\mu$, so
the piece's end speeds in $v$ become $\sigma_k\mu$ at its start and $\sigma_k/\mu$ at its end. A
piece written with numerator degree $m$ over a weight of degree $d < m$, as one carrying a field is
(§4.2), is first degree-elevated in its weight to degree $m$ and then reweighted, so it enters with
$d = m$. Any field written in the piece's own parameter is carried by the same weights, so the
field, like the shape, is unchanged as a function of the point.

**Continuity at each joint.** At the joint between piece $k$ and piece $k + 1$ (indices modulo $n$)
the speeds agree when

$$
\sigma_k\,\beta_k = \sigma_{k+1}\,\alpha_{k+1} .
$$

Where one of the two pieces is fixed, its slope is 1 and the free piece takes the whole ratio. With
piece $k + 1$ fixed,

$$
\beta_k = \frac{\sigma_{k+1}}{\sigma_k}, \qquad \alpha_{k+1} = 1 ,
$$

and likewise with piece $k$ fixed, $\alpha_{k+1} = \sigma_k/\sigma_{k+1}$. Where both are free, the
joint fixes one product and leaves its common speed open. Taking it as the geometric mean of the
two speeds, $\bar\sigma = \sqrt{\sigma_k\sigma_{k+1}}$, gives

$$
\beta_k = \sqrt{\frac{\sigma_{k+1}}{\sigma_k}}, \qquad
\alpha_{k+1} = \sqrt{\frac{\sigma_k}{\sigma_{k+1}}} = \frac{1}{\beta_k},
$$

which deforms the two pieces equally and oppositely in the logarithm of their speeds. Either way a
piece whose speeds already match the neighbor's is unchanged at that end. The joints are
independent, so the $n$ joints of a closed chain are solved one at a time.

**The result stays rational.** A rational piece $\mathbf{C}_k = \mathbf{N}_k/W_k$ of degree $p$ in
$t$, composed with a polynomial of degree $j$, is $\mathbf{N}_k(r_k(f))/W_k(r_k(f))$, rational of
degree $jp$ in $f$: $j$ for a line and $2j$ for an arc. Its shape is unchanged, since only the
parameter moves. Any field written in the piece's own parameter $t$ (§4.2) is composed with the
same polynomial and its degree is multiplied likewise. A fixed piece and its field keep their own
degree, which is why the corners, where a field changes, are the fixed pieces.

**No edge in a blend.** Each cross-section's unit tangent is continuous at its joints, since its
pieces meet with a common tangent, and now so is its speed, so its derivative in $v$ is continuous
there. A blend of two such cross-sections alone, as in a ruled loft or a loft whose lengthwise
fields are parallel to the axis, is a combination of them at equal $v$ (§1.1), so its derivative is
continuous there too: in §2.1's edge formula $b_+ = b_-$, and $\gamma = 0$ at every joint, whatever
the angle $\varphi$ between the two cross-sections' tangents. A lengthwise field along the
cross-section's normal adds that normal's derivative, which jumps at a joint where the curvature
does (from a line's zero to an arc's $1/r$); the reparameterization does not remove that term.

#### Parameterization

With the shares $\Delta_k$ given and $\sigma_k = L_k e_k/\Delta_k$, a free piece $k$ has

$$
\alpha_k = \begin{cases} \sigma_{k-1}/\sigma_k & \text{piece } k - 1 \text{ fixed} \\
\sqrt{\sigma_{k-1}/\sigma_k} & \text{piece } k - 1 \text{ free} \end{cases}, \qquad
\beta_k = \begin{cases} \sigma_{k+1}/\sigma_k & \text{piece } k + 1 \text{ fixed} \\
\sqrt{\sigma_{k+1}/\sigma_k} & \text{piece } k + 1 \text{ free} \end{cases},
$$

and its polynomial has degree

$$
j_k = \begin{cases} 3 & \max(\alpha_k, \beta_k) \le 3 \\
\max\!\big(4,\ \lceil \alpha_k + \beta_k \rceil\big) & \text{otherwise.} \end{cases}
$$

The slopes depend on the shares, which are common to the two cross-sections a loft joins, so a
cross-section shared by two lofted spans is in general reparameterized differently in each. Where
the shares are in proportion to the piece's lengths, $\sigma_k$ is the same for every line and
differs on an arc only by $e_k$ (0.900 on a quarter circle), so the slopes stay near 1. They move
from 1 where a piece's share departs from its own length on one cross-section, as when a short half
side meets a long corner.

#### Bounds and Degenerate Cases

- **Monotonicity.** The polynomial must keep $r_k'(f) \ge 0$ on $[0, 1]$, or the piece runs
  backward and the cross-section crosses itself. For the cubic a sufficient condition is
  $0 \le \alpha_k, \beta_k \le 3$ (Fritsch and Carlson). For degree $j$, nondecreasing Bernstein
  coefficients suffice, since the derivative's coefficients are then nonnegative; the evenly spaced
  coefficients above are nondecreasing when $\alpha_k/j \le 1 - \beta_k/j$, that is
  $j \ge \alpha_k + \beta_k$.
- **Degree beyond the cubic.** A degree $j$ above 3 multiplies an arc's degree by $j$, which a
  field across it multiplies again, so it is taken only on straight pieces, whose field is constant.
  A free arc, such as a circle's half side, needing a slope above 3 is refused.
- **Zero-length pieces.** A piece with $L_k = 0$ has $\sigma_k = 0$, and the geometric mean then
  forces its neighbors' slopes, and their speeds, to zero at the joint. A section between such a
  cross-section and one whose speed there is not zero has curvature that grows without bound toward
  the first, so every piece must have positive length (§4.1).
- **Degree.** A free piece has $j_k$ times its own degree, and so does every field written on it; a
  fixed piece keeps its own. A system with a maximum B-spline degree bounds the fields that can be
  carried (§4.2).
- **Rational-linear reparameterization.** It sets one ratio, end speed over start speed, scaled by
  $1/\mu^2$, so between two fixed pieces of one chain it can match the speed ratio across one
  joint per reparameterized piece. It cannot match two joints of the same piece independently.
  Its weights span a factor of $\mu^m$, which grows quickly where the needed ratio is far from 1
  (about $10^7$ at $\mu = 6$, $m = 9$); where the shares follow the pieces' lengths, $\mu$ stays
  near 1.

### 3.3 A transition whose unit normal is rational

#### Problem Statement

A transition leaves a straight side with zero curvature and meets a circular arc of radius $R$ (m)
with the arc's tangent and curvature $1/R$ (m⁻¹), turning through $\phi$ (rad) over a path length
$L_t$ (m), with its curvature rising monotonically. A lengthwise field along the cross-section's
unit normal $\hat{\mathbf{n}}$ is held exactly by a rational surface only if $\hat{\mathbf{n}}$ is
rational in the curve's parameter. The problem is to find the polynomial transitions for which it
is, and the conditions that fix them.

#### Derivation

Write the plane as the complex numbers, with the side along the positive real axis and the
transition starting at the origin. For a polynomial curve $\mathbf{C}(t)$, $t \in [0, 1]$, the unit
normal is $\hat{\mathbf{n}} = i\,\mathbf{C}'/\lvert\mathbf{C}'\rvert$, rational only if the speed
$\lvert\mathbf{C}'\rvert$ is a polynomial. That holds when the derivative is a square,

$$
\mathbf{C}'(t) = w(t)^2, \qquad \lvert\mathbf{C}'(t)\rvert = \lvert w(t)\rvert^2 ,
$$

for a complex polynomial $w$: a Pythagorean-hodograph (PH) curve. With $w$ linear the curve is a
cubic whose two control legs make equal angles with the middle one; a transition's first three
control points must lie on the side's line for zero start curvature, so a PH cubic transition is
straight. The least PH transition is therefore the quintic, with $w$ quadratic and Bernstein
coefficients $w_0$, $w_1$, $w_2$ (m$^{1/2}$). Then

$$
\hat{\mathbf{n}}(t) = \frac{i\,w(t)^2}{\lvert w(t)\rvert^2},
$$

a polynomial of degree 4 over the speed, of degree 4.

**Curvature.** From $\mathbf{C}' = w^2$ and $\mathbf{C}'' = 2ww'$,

$$
\kappa = \frac{\operatorname{Im}\big(\overline{\mathbf{C}'}\,\mathbf{C}''\big)}{\lvert\mathbf{C}'\rvert^3}
= \frac{\operatorname{Im}\big(2\bar{w}^2 w w'\big)}{\lvert w\rvert^6}
= \frac{2\operatorname{Im}\big(\bar{w}\,w'\big)}{\lvert w\rvert^4} .
$$

**End conditions.** The start tangent lies along the side when $w_0^2$ is real and positive, so
$w_0$ is real; take $w_0 > 0$. With $w'(0) = 2(w_1 - w_0)$, zero start curvature needs
$\operatorname{Im}(w_0 w_1) = 0$, so $w_1$ is real. The end tangent is at angle $\phi$ when
$w_2 = \rho\,e^{i\phi/2}$ with $\rho > 0$ (m$^{1/2}$). With $w'(1) = 2(w_2 - w_1)$,

$$
\kappa(1) = \frac{2\operatorname{Im}\big(\bar{w}_2 \cdot 2(w_2 - w_1)\big)}{\rho^4}
= \frac{4 w_1 \sin(\phi/2)}{\rho^3},
$$

and setting it to $1/R$ gives

$$
w_1 = \frac{\rho^3}{4R\sin(\phi/2)} .
$$

**Length.** The speed $\lvert w\rvert^2$ has Bernstein coefficients of degree 4

$$
\sigma_0 = w_0^2,\quad \sigma_1 = w_0 w_1,\quad
\sigma_2 = \tfrac{1}{3}\big(2w_1^2 + w_0\rho\cos\tfrac{\phi}{2}\big),\quad
\sigma_3 = w_1\rho\cos\tfrac{\phi}{2},\quad \sigma_4 = \rho^2 ,
$$

and a Bernstein polynomial's integral over $[0, 1]$ is the mean of its coefficients, so

$$
L_t = \frac{1}{5}\sum_{k=0}^{4}\sigma_k ,
$$

a quadratic in $w_0$ with positive leading coefficient.

**Control points.** The derivative $w^2$ has Bernstein coefficients of degree 4
$h_0 = w_0^2$, $h_1 = w_0w_1$, $h_2 = \tfrac{1}{3}(2w_1^2 + w_0w_2)$, $h_3 = w_1w_2$,
$h_4 = w_2^2$, and the curve's control points are $\mathbf{P}_0 = 0$,
$\mathbf{P}_{k+1} = \mathbf{P}_k + h_k/5$.

#### Parameterization

Given $R$ and $L_t$, the free numbers are $\rho$ and $\phi$: $w_1$ follows from the end curvature,
and $w_0$ is the positive root of the length's quadratic. Scaling $R$ scales $w$ by $\sqrt{R}$ and
the curve by $R$, so the shape depends on $L_t/R$ only. Over its speed the transition is rational
of degree $5 + 4 = 9$ in position, and a field along the axis and the normal with a spread of
degree $q$ (dimensionless) in its own parameter has numerator degree $4 + q$, so the transition
with its field enters §4.2 with $m = \max(9, 4 + q)$ and $d = 4$.

#### Bounds and Degenerate Cases

- **A positive start coefficient.** The length's quadratic must have a positive root; where both
  roots are negative or complex, the chosen $\rho$ and $\phi$ give no transition of that length.
- **Monotone curvature.** It is not implied by the end conditions. It must be checked over
  $[0, 1]$, for instance by the sign of $\mathrm{d}\kappa/\mathrm{d}s$ (m⁻²), and it bounds the
  admissible $\rho$ and $\phi$. PH quintic spirals with monotone curvature joining a line to a
  circle are known in the literature (Walton and Meek).
- **A corner without an arc.** Where the corner's turn $\Theta$ (rad) is below $2\phi$, the
  transition turns $\Theta/2$ and its end curvature is a free value below $1/R$, set in place of
  $1/R$ in the end condition.
- **The turn.** $\phi < \pi$ keeps $\sin(\phi/2) > 0$; a transition turning more than the corner
  is not a transition.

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
parameter interval on both cross-sections a loft joins. Where one cross-section lacks a segment
the other has, the missing segment is cut from the cross-section that lacks it, so that it has a
positive length (§3.2's bounds exclude a segment of zero length).

**A circle beside a rounded rectangle.** A circle of radius $R$ (m) has no sides. Write a quarter
of the rectangle as a half side of length $a_1$, a corner arc of length $c$ and a half side of
length $a_2$ (m), the half sides ending at the side midpoints. The circle's quarter is cut into
three arcs in the same proportions, turning

$$
\phi_1 = \frac{\pi}{2}\,\frac{a_1}{a_1 + c + a_2}, \qquad
\phi_c = \frac{\pi}{2}\,\frac{c}{a_1 + c + a_2}, \qquad
\phi_2 = \frac{\pi}{2}\,\frac{a_2}{a_1 + c + a_2}
$$

(rad), from the circle's point facing that side midpoint. Each arc is an exact rational quadratic
(§3.1), the quarter points are joints on both cross-sections, and the circle's pieces have the
rectangle's proportions, so with shares in proportion to the pieces' lengths their speeds in $v$
nearly match and §3.2's slopes stay near 1. A circle is cut afresh for each neighbor, so a circle
between two lofted spans can have different joints on its two sides.

**Two circles.** A loft between two circles cut alike joins points at equal angles about the axis,
so with lengthwise fields that act along the radius every section is a circle, whatever the common
cut. Cut differently, it joins points at different angles, and its sections are not round.

#### Parameterization

With $n_s$ segments per cross-section, segment $q$ assigned the interval $[v_q, v_{q+1}]$ on both
cross-sections, and each segment of degree at most $p$ after elevation, the common knot vector has
interior knots of multiplicity $p$ at each $v_q$ (so that each segment is independent) and each
cross-section has $n_s\,p + 1$ control points. One share rule assigns each segment an interval in
proportion to its two cross-sections' lengths averaged,

$$
\Delta_q = \frac{L_q^{a} + L_q^{b}}{\sum_j \left(L_j^{a} + L_j^{b}\right)},
$$

with $L_q^{a}$ and $L_q^{b}$ (m) the segment's lengths on the two cross-sections. The shares do not
change the direction of a blend's tangent across a joint, since they scale both cross-sections'
derivatives alike there and cancel; they change how fast the blend moves within each segment.

#### Bounds and Degenerate Cases

- A segment of zero length has zero speed. Without §3.2 it is a step in speed of the kind §2.1
  shows makes an edge in any blend where the tangents at that parameter differ; with §3.2 it forces
  its neighbors' speeds to zero and the blend's curvature grows without bound toward it. Every
  segment is therefore given a positive length.
- A circle cut in a neighbor's proportions has only the symmetries of that neighbor's cut. A loft
  keeps a symmetry of both its cross-sections exactly when the symmetry moves $v$ alike on both, so
  a loft between two circles cut differently can lose a rotation or a mirror plane both circles
  have.
- Knot multiplicity $p$ at a joint allows a tangent or curvature discontinuity in the surface
  across that parameter line; the surface is as smooth there as the cross-sections' own joints
  and the lengthwise interpolation make it, and no smoother.
- Degree elevation and knot insertion only add control points; the shape is unchanged to
  rounding.

### 4.2 The surface through compatible cross-sections

#### Problem Statement

Given the two cross-sections of one span, compatible (§4.1) and reparameterized (§3.2), with
their lengthwise derivative fields, build the span's surface so that every section is exactly the
combination §1.1 defines.

#### Derivation

On one segment write each cross-section and its fields over a common denominator: for
cross-section $a$, $\mathbf{C}_a = \mathbf{N}_a/W_a$, $\mathbf{D}_a = \mathbf{M}_a/W_a$ and
$\mathbf{E}_a = \mathbf{K}_a/W_a$, polynomials in $v$ over a weight $W_a(v) > 0$, and likewise for
$b$. With the lengthwise Hermite basis $h_0, \dots, h_5$ of §1.1 on $u \in [0, 1]$, the span is

$$
\mathbf{S}(u, v) = h_0\mathbf{C}_a + h_1\mathbf{D}_a + h_2\mathbf{E}_a
 + h_3\mathbf{E}_b + h_4\mathbf{D}_b + h_5\mathbf{C}_b ,
$$

and putting both over $W_a W_b$,

$$
\mathbf{S}(u, v) = \frac{W_b\,\big(h_0\mathbf{N}_a + h_1\mathbf{M}_a + h_2\mathbf{K}_a\big)
 + W_a\,\big(h_5\mathbf{N}_b + h_4\mathbf{M}_b + h_3\mathbf{K}_b\big)}{W_a\,W_b} .
$$

The denominator does not depend on $u$, so this is a rational tensor-product Bézier patch whose
weights are the coefficients of $W_a W_b$, polynomial of the Hermite basis's degree along the span.
Every section is exactly the combination §1.1 defines, with the two cross-sections' corresponding
features at equal $v$, so §2.1's misalignment term is small wherever curvature changes.

**One span at a time.** §3.2 reparameterizes a cross-section from both cross-sections of its span,
so a cross-section shared by two spans is parameterized differently in each, and no single
tensor-product surface passes through all the cross-sections. Each span is its own surface, and two
spans meet along their common cross-section. Their derivatives across it agree wherever the
lengthwise fields are functions of the cross-section's points rather than of a span's $v$: a
point of the cross-section then has the same position and field in both spans, at different values
of $v$.

#### Parameterization

The lengthwise degree is 3 where tangent continuity is required across a cross-section and 5
where curvature continuity is, matching the Hermite conditions of §1.1. Round the body, with $m$ the
degree of a cross-section's numerators and $d$ that of its weight on the segment, the patch has degree

$$
\max\big(m_a + d_b,\ m_b + d_a\big) .
$$

Between two fixed corner arcs of §3.2 ($m = d = 2$) it is 4. A field that adds a polynomial spread
of degree $q$ in a fixed arc's own parameter raises that cross-section's $m$ to $2 + q$, so the
patch has degree $4 + q$ where one cross-section spreads its field, and $4 + q$ still where both do:
each spread is written over its own arc's weight, so $d$ stays 2 on both and the maximum is
$(2 + q) + 2$.
Between two straight half sides it is the larger of their polynomials' degrees $j$. A free arc
reparameterized by a cubic enters with $m = d = 6$: 9 beside a straight half side, 12 beside
another. A piece reparameterized rational-linearly (§3.2) enters with $d = m$: the transition of
§3.3, with $m = 9$, has degree $9 + 2 = 11$ beside an arc with constant controls and
$(2 + q) + 9 = 16$ beside an arc that spreads its field, and $9 + 9 = 18$ beside an unreparameterized
transition.

#### Bounds and Degenerate Cases

- Interpolating the cross-sections' homogeneous control points lengthwise, with their weights
  blended, would give a rational surface whose sections between cross-sections are not this
  combination: where the two weights differ, as between arcs of different turn, its sections are
  rational curves that are not the combination of the two cross-sections. The product of weights
  avoids that, at the cost of degree.
- The degree round the body grows with every factor above; a system with a maximum B-spline degree
  bounds which fields a span can carry exactly.
- A point cross-section is a degenerate compatible curve, all of whose control points coincide and
  whose speed is zero, so §3.2 leaves it unreparameterized; the surface closes there with a normal
  defined only by the limit of its neighbors.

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
| R. T. Farouki, *Pythagorean-Hodograph Curves: Algebra and Geometry Inseparable*, Springer, 2008 | Planar PH curves in complex form, their polynomial speed and rational normal (§3.3) |
| D. J. Walton and D. S. Meek, "G2 curve design with a pair of Pythagorean Hodograph quintic spiral segments", *Computer Aided Geometric Design* 24(5), 2007 | PH quintic spirals with monotone curvature between a line and a circle (§3.3) |
| F. N. Fritsch and R. E. Carlson, "Monotone Piecewise Cubic Interpolation", *SIAM Journal on Numerical Analysis* 17(2), 238–246, 1980 | The sufficient condition for a cubic's monotonicity used in §3.2 |
