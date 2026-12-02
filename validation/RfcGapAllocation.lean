import Lean

namespace LexiNorm.RfcGapAllocation

/-- A stable local prefix within a group, taken before restoring overall local order. -/
def prefixFor {α : Type} (ranked : List α) (group : α → Bool) (n : Nat) : List α :=
  (ranked.filter group).take n

theorem accepted {α : Type} {ranked : List α} {group : α → Bool} {n : Nat} {a : α}
    (h : a ∈ prefixFor ranked group n) : group a = true :=
  (List.mem_filter.mp (List.mem_of_mem_take h)).2

/-- Reordering the two feasible prefixes does not change either quota or the total budget. -/
theorem allocation_counts {α : Type} (ranked result : List α) (singleton : α → Bool)
    (q m : Nat) (hq : q ≤ (ranked.filter singleton).length)
    (hm : m ≤ (ranked.filter (fun a => !singleton a)).length)
    (order : result.Perm (prefixFor ranked singleton q ++ prefixFor ranked (fun a => !singleton a) m)) :
    result.countP singleton = q ∧ result.countP (fun a => !singleton a) = m ∧ result.length = q + m := by
  let single := prefixFor ranked singleton q
  let multi := prefixFor ranked (fun a => !singleton a) m
  have ls : single.length = q := List.length_take_of_le hq
  have lm : multi.length = m := List.length_take_of_le hm
  have ins : ∀ a ∈ single, singleton a = true := fun _ h => accepted h
  have inm : ∀ a ∈ multi, (!singleton a) = true :=
    fun _ h => accepted (group := fun a => !singleton a) h
  have cs : single.countP singleton = single.length := List.countP_eq_length.mpr ins
  have cm : multi.countP (fun a => !singleton a) = multi.length := List.countP_eq_length.mpr inm
  have zs : single.countP (fun a => !singleton a) = 0 :=
    List.countP_eq_zero.mpr (fun a h => by simp [ins a h])
  have zm : multi.countP singleton = 0 :=
    List.countP_eq_zero.mpr (fun a h => by simpa using inm a h)
  change result.Perm (single ++ multi) at order
  constructor
  · rw [List.Perm.countP_eq singleton order, List.countP_append, cs, zm, ls, Nat.add_zero]
  constructor
  · rw [List.Perm.countP_eq (fun a => !singleton a) order, List.countP_append, zs, cm, lm, Nat.zero_add]
  · rw [order.length_eq, List.length_append, ls, lm]

end LexiNorm.RfcGapAllocation
