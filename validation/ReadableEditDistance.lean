import Lean

namespace LexiNorm.ReadableEditDistance

inductive Step : List Char → List Char → Prop where
  | insert (pre post : List Char) (c : Char) :
      Step (pre ++ post) (pre ++ c :: post)
  | delete (pre post : List Char) (c : Char) :
      Step (pre ++ c :: post) (pre ++ post)
  | substitute (pre post : List Char) (a b : Char) :
      Step (pre ++ a :: post) (pre ++ b :: post)

theorem reverse_step {a b : List Char} (h : Step a b) : Step b a := by
  cases h with
  | insert p s c => exact .delete p s c
  | delete p s c => exact .insert p s c
  | substitute p s c d => exact .substitute p s d c

inductive Script : List Char → List Char → Nat → Prop where
  | done (text : List Char) : Script text text 0
  | cons {a b c : List Char} {n : Nat} :
      Step a b → Script b c n → Script a c (n + 1)

def Minimum (source reference : List Char) (distance : Nat) : Prop :=
  Script source reference distance ∧
    ∀ n, Script source reference n → distance ≤ n

theorem one_step_minimum_bound {a b ref : List Char} {da db : Nat}
    (step : Step a b) (old : Minimum a ref da) (new : Minimum b ref db) :
    da ≤ db + 1 ∧ db ≤ da + 1 := by
  exact ⟨old.2 _ (.cons step new.1), new.2 _ (.cons (reverse_step step) old.1)⟩

theorem inserting_space_minimum_bound {p s ref : List Char} {da db : Nat}
    (old : Minimum (p ++ s) ref da)
    (new : Minimum (p ++ ' ' :: s) ref db) :
    da ≤ db + 1 ∧ db ≤ da + 1 :=
  one_step_minimum_bound (.insert p s ' ') old new

theorem deleting_space_minimum_bound {p s ref : List Char} {da db : Nat}
    (old : Minimum (p ++ ' ' :: s) ref da)
    (new : Minimum (p ++ s) ref db) :
    da ≤ db + 1 ∧ db ≤ da + 1 :=
  one_step_minimum_bound (.delete p s ' ') old new

end LexiNorm.ReadableEditDistance
