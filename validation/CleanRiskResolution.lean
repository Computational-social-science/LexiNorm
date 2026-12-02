import Lean

namespace LexiNorm.CleanRiskResolution

/-- If the harm sets are nested, every fixed sample has at least as many hits
    under the larger set. The sample is shared by the two counterfactuals. -/
theorem count_mono {α : Type} (sample : List α) (small large : α → Bool)
    (nested : ∀ a, small a = true → large a = true) :
    sample.countP small ≤ sample.countP large := by
  induction sample with
  | nil => simp
  | cons a rest ih =>
    cases hs : small a <;> cases hl : large a
    · simpa [List.countP_cons, hs, hl] using ih
    · simp [hs, hl]
      omega
    · have impossible := nested a hs
      simp [hl] at impossible
    · simpa [List.countP_cons, hs, hl] using ih

/-- The lower-tail event for the larger harm set is contained in the one for
    the smaller set. Averaging over the same uniform samples preserves this order. -/
theorem lower_tail_nested {α : Type} (sample : List α) (small large : α → Bool)
    (nested : ∀ a, small a = true → large a = true) (x : Nat)
    (tail : sample.countP large ≤ x) : sample.countP small ≤ x :=
  Nat.le_trans (count_mono sample small large nested) tail

/-- Under a shared permutation, extending the sampled prefix can only decrease
    the lower-tail event. This justifies the direction of the sample-size search. -/
theorem lower_tail_prefix {α : Type} (sample extra : List α) (harm : α → Bool)
    (x : Nat) (tail : (sample ++ extra).countP harm ≤ x) :
    sample.countP harm ≤ x := by
  rw [List.countP_append] at tail
  omega

end LexiNorm.CleanRiskResolution

namespace LexiNorm.CleanCensus

/-- Partition by ascertainment. Even if all missing outcomes depend on harm,
    the unseen count cannot exceed the number of unobserved units. -/
theorem missing_bounds (observed affectedMissing missing totalAffected : Nat)
    (partition : totalAffected = observed + affectedMissing)
    (bounded : affectedMissing ≤ missing) :
    observed ≤ totalAffected ∧ totalAffected ≤ observed + missing := by omega

theorem complete_identifies (observed affectedMissing totalAffected : Nat)
    (partition : totalAffected = observed + affectedMissing)
    (complete : affectedMissing ≤ 0) : totalAffected = observed := by omega

end LexiNorm.CleanCensus
