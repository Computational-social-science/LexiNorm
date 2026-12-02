import Lean

namespace LexiNorm.AlignedGapNet

-- Each pair describes a scorable original gap: (initially wrong, toggled).
def count (p : Bool × Bool → Bool) : List (Bool × Bool) → Nat
  | [] => 0
  | g :: tail => (if p g then 1 else 0) + count p tail

def original (g : Bool × Bool) := g.1
def remaining (g : Bool × Bool) := xor g.1 g.2
def repaired (g : Bool × Bool) := g.1 && g.2
def spoiled (g : Bool × Bool) := !g.1 && g.2

theorem balance (gaps : List (Bool × Bool)) :
    count original gaps + count spoiled gaps =
    count remaining gaps + count repaired gaps := by
  induction gaps with
  | nil => rfl
  | cons g tail ih =>
    rcases g with ⟨wrong, toggled⟩
    cases wrong <;> cases toggled <;>
      simp [count, original, remaining, repaired, spoiled] at ih ⊢ <;> omega

theorem unresolved_bounds (known : Int) (gains losses unresolved : Nat)
    (partition : gains + losses = unresolved) :
    known - unresolved ≤ known + gains - losses ∧
    known + gains - losses ≤ known + unresolved := by omega

end LexiNorm.AlignedGapNet
