import Lean

namespace LexiNorm.LineEvidence

/-- Error in the number of ASCII spaces at one fixed gap of a common text skeleton. -/
def widthError (observed target : Nat) : Nat := observed - target + (target - observed)

/-- Each issued edit toggles an original zero- or one-space gap once. -/
structure Flip where
  present : Bool
  target : Nat

def Flip.before (f : Flip) : Nat := if f.present then 1 else 0
def Flip.after (f : Flip) : Nat := if f.present then 0 else 1

theorem unit_step (f : Flip) :
    widthError f.before f.target + 1 = widthError f.after f.target ∨
    widthError f.after f.target + 1 = widthError f.before f.target := by
  obtain ⟨present, target⟩ := f
  cases present <;> simp [Flip.before, Flip.after, widthError] <;> omega

def towards (f : Flip) : Bool := decide (widthError f.after f.target < widthError f.before f.target)

/-- At equal positive issuance, fewer distance-increasing flips implies more distance-decreasing flips.
The caller establishes that each list contains distinct sites. Non-binary reference widths are allowed. -/
theorem complementary_counts (xs : List Flip) :
    xs.countP towards + xs.countP (fun f => !towards f) = xs.length := by
  induction xs with
  | nil => rfl
  | cons f tail ih =>
    cases h : towards f <;> simp [h] <;> omega

theorem matched_distance (a b : List Flip) (budget : a.length = b.length)
    (fewer : a.countP (fun f => !towards f) < b.countP (fun f => !towards f)) :
    b.countP towards < a.countP towards := by
  have ha := complementary_counts a
  have hb := complementary_counts b
  omega

/-- Deleting a single space against a width-two target increases an existing error. -/
example : widthError 1 2 = 1 ∧ widthError 0 2 = 2 := by decide

end LexiNorm.LineEvidence
