import Lean

namespace LexiNorm.EditionVotes

inductive Cell where
  | zeroBoth | tiedPositive | desiredWeak | rivalWeak | desiredSupported | rivalSupported
  deriving DecidableEq

open Cell

def classify (d r : Nat) : Cell :=
  if d = r then
    if d = 0 then zeroBoth else tiedPositive
  else if r < d then
    if 2 ≤ d then desiredSupported else desiredWeak
  else
    if 2 ≤ r then rivalSupported else rivalWeak

def describes (d r : Nat) : Cell → Prop
  | zeroBoth => d = 0 ∧ r = 0
  | tiedPositive => d = r ∧ 0 < d
  | desiredWeak => r < d ∧ d < 2
  | rivalWeak => d < r ∧ r < 2
  | desiredSupported => r < d ∧ 2 ≤ d
  | rivalSupported => d < r ∧ 2 ≤ r

theorem classify_iff_describes (d r : Nat) (c : Cell) :
    classify d r = c ↔ describes d r c := by
  unfold classify
  repeat' first | split | cases c | simp [describes] | omega

theorem exactly_one_cell (d r : Nat) :
    ∃ c, describes d r c ∧ ∀ other, describes d r other → other = c := by
  refine ⟨classify d r, (classify_iff_describes d r _).1 rfl, ?_⟩
  intro other h
  exact ((classify_iff_describes d r other).2 h).symm

theorem swap_direction (d r : Nat) :
    classify d r = desiredSupported ↔ classify r d = rivalSupported := by
  simp [classify_iff_describes, describes]

def endorse (d r : Nat) : Bool := decide (r < d ∧ 2 ≤ d)

def combined (incumbent : Bool) (original changed : Nat) : Bool :=
  (incumbent && !endorse original changed) || endorse changed original

-- In a tie or below both support thresholds, context cannot change the decision.
theorem neutral_keeps_incumbent (incumbent : Bool) (original changed : Nat)
    (neutral : original = changed ∨ (original < 2 ∧ changed < 2)) :
    combined incumbent original changed = incumbent := by
  have a : ¬ (changed < original ∧ 2 ≤ original) := by omega
  have b : ¬ (original < changed ∧ 2 ≤ changed) := by omega
  simp [combined, endorse, a, b]

theorem supported_original_vetoes (incumbent : Bool) (original changed : Nat)
    (h : changed < original ∧ 2 ≤ original) :
    combined incumbent original changed = false := by
  have opposite : ¬ (original < changed ∧ 2 ≤ changed) := by omega
  simp [combined, endorse, h, opposite]

theorem supported_change_adds (incumbent : Bool) (original changed : Nat)
    (h : original < changed ∧ 2 ≤ changed) :
    combined incumbent original changed = true := by
  simp [combined, endorse, h]

end LexiNorm.EditionVotes
