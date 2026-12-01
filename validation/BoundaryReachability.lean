import Lean

namespace LexiNorm

def nonspace : List Char → List Char
  | [] => []
  | c :: rest => if c = ' ' then nonspace rest else c :: nonspace rest

theorem insertSpace (before after : List Char) :
    nonspace (before ++ [' '] ++ after) = nonspace (before ++ after) := by
  induction before with
  | nil => simp [nonspace]
  | cons c rest ih =>
    simp [List.append_assoc] at ih
    simp [nonspace, List.append_assoc, ih]

theorem splitPreservesNonspace (before lhs rhs after : List Char) :
    nonspace (before ++ lhs ++ [' '] ++ rhs ++ after) =
      nonspace (before ++ lhs ++ rhs ++ after) := by
  simpa only [List.append_assoc] using insertSpace (before ++ lhs) (rhs ++ after)

end LexiNorm
