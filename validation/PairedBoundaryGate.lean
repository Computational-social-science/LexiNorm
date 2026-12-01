import Lean

namespace PairedBoundaryGate

def count (p : Bool × Bool → Bool) (rows : List (Bool × Bool)) : Nat :=
  (rows.filter p).length

def baseline (rows : List (Bool × Bool)) : Nat := count Prod.fst rows
def candidate (rows : List (Bool × Bool)) : Nat := count Prod.snd rows
def improved (rows : List (Bool × Bool)) : Nat := count (fun x => !x.1 && x.2) rows
def regressed (rows : List (Bool × Bool)) : Nat := count (fun x => x.1 && !x.2) rows

theorem pairedCountIdentity (rows : List (Bool × Bool)) :
    candidate rows + regressed rows = baseline rows + improved rows := by
  induction rows with
  | nil => rfl
  | cons row rows ih =>
    obtain ⟨left, right⟩ := row
    cases left <;> cases right <;>
      simp [candidate, regressed, baseline, improved, count, List.filter] at * <;> omega

theorem zeroRegressionImpliesRetention (rows : List (Bool × Bool))
    (h : regressed rows = 0) (row : Bool × Bool) (hr : row ∈ rows)
    (hb : row.1 = true) : row.2 = true := by
  cases hc : row.2
  · have filtered : row ∈ rows.filter (fun x => x.1 && !x.2) := by
      exact List.mem_filter.mpr ⟨hr, by simp [hb, hc]⟩
    have empty : rows.filter (fun x => x.1 && !x.2) = [] := by
      change (rows.filter (fun x => x.1 && !x.2)).length = 0 at h
      cases hfilter : rows.filter (fun x => x.1 && !x.2) with
      | nil => rfl
      | cons head tail => simp [hfilter] at h
    rw [empty] at filtered
    simp at filtered
  · rfl

end PairedBoundaryGate
