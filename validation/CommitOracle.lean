import Lean

namespace LexiNorm.CommitOracle

inductive SpaceChange : List Char → List Char → Prop where
  | insert (left right : List Char) : SpaceChange (left ++ right) (left ++ (' ' :: right))
  | delete (left right : List Char) : SpaceChange (left ++ (' ' :: right)) (left ++ right)

theorem preservesNonspace {before after : List Char} (edit : SpaceChange before after) :
    before.filter (· != ' ') = after.filter (· != ' ') := by
  cases edit <;> simp [List.filter_append]

def survives (observed : List Bool) : Bool := observed.all id

theorem everyObservedRevision {observed : List Bool} (ok : survives observed = true) :
    ∀ value ∈ observed, value = true := by
  simpa [survives, List.all_eq_true] using ok

theorem aReversionCannotSurvive (earlier later : List Bool) :
    survives (earlier ++ false :: later) = false := by
  simp [survives, List.all_append]

end LexiNorm.CommitOracle
