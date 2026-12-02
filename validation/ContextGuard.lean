import Std

namespace LexiNorm.ContextGuard

/-- Isolated effects of an edit relative to the unchanged transcription. -/
inductive Effect
  | improves
  | unchanged
  | worsens
  deriving DecidableEq

def signedNet (effects : List Effect) : Int :=
  effects.count .improves - effects.count .worsens

/-- Filtering effects into retained and rejected lists preserves their totals. -/
theorem signedNet_partition (retained rejected : List Effect) :
    signedNet (retained ++ rejected) =
      signedNet retained + signedNet rejected := by
  simp [signedNet, List.count_append]
  omega

/-- A guard's isolated gain over the original edits equals rejected harms
    minus rejected benefits. This is an arithmetic identity only. -/
theorem guard_gain_eq_rejected_harm_minus_benefit
    (retained rejected : List Effect) :
    signedNet retained - signedNet (retained ++ rejected) =
      rejected.count .worsens - rejected.count .improves := by
  rw [signedNet_partition]
  simp [signedNet]
  omega

/-- The guard strictly improves the isolated net exactly when it rejects
    more worsening edits than improving edits. -/
theorem guard_strictly_better_iff
    (retained rejected : List Effect) :
    signedNet retained > signedNet (retained ++ rejected) ↔
      rejected.count .worsens > rejected.count .improves := by
  have h := guard_gain_eq_rejected_harm_minus_benefit retained rejected
  omega

/-- Matching insertions and deletions separately also matches total issuance. -/
theorem direction_matched_budget
    (guardInsert guardDelete baselineInsert baselineDelete : Nat)
    (insertions : guardInsert = baselineInsert)
    (deletions : guardDelete = baselineDelete) :
    guardInsert + guardDelete = baselineInsert + baselineDelete := by
  omega

-- Applying retained edits together can interact through the optimal alignment.
-- This isolated-effect theorem does not establish a joint distance improvement.
-- The joined strings still require a separate measurement.

end LexiNorm.ContextGuard
