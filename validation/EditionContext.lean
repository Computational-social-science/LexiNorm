import Lean

namespace LexiNorm.EditionContext

def veto {α : Type} (blocked : α → Bool) (baseline : List α) : List α :=
  baseline.filter (fun edit => !(blocked edit))

theorem retained_is_baseline {α : Type} (blocked : α → Bool)
    (baseline : List α) (edit : α) (kept : edit ∈ veto blocked baseline) :
    edit ∈ baseline := by
  exact (List.mem_filter.mp kept).1

-- A replay toggles distinct coordinates once each. The coordinate map has
-- changed at some position exactly when its list of toggles is nonempty.
def outputAt (original : Nat → Bool) (edits : List Nat) (position : Nat) : Bool :=
  if position ∈ edits then !(original position) else original position

theorem changes_iff_toggled (original : Nat → Bool) (edits : List Nat) (position : Nat) :
    outputAt original edits position ≠ original position ↔ position ∈ edits := by
  by_cases h : position ∈ edits
  · cases b : original position <;> simp [outputAt, h, b]
  · simp [outputAt, h]

theorem veto_cannot_newly_alter (original : Nat → Bool) (baseline : List Nat)
    (blocked : Nat → Bool) (position : Nat)
    (altered : outputAt original (veto blocked baseline) position ≠ original position) :
    outputAt original baseline position ≠ original position := by
  apply (changes_iff_toggled original baseline position).2
  exact retained_is_baseline blocked baseline position
    ((changes_iff_toggled original (veto blocked baseline) position).1 altered)

theorem veto_cannot_newly_alter_passage
    (original : Nat → Bool) (baseline : List Nat) (blocked : Nat → Bool)
    (altered : ∃ position, outputAt original (veto blocked baseline) position ≠ original position) :
    ∃ position, outputAt original baseline position ≠ original position := by
  obtain ⟨position, changed⟩ := altered
  exact ⟨position, veto_cannot_newly_alter original baseline blocked position changed⟩

example :
    outputAt (fun _ => false) [0] 0 = true ∧
    outputAt (fun _ => false) (veto (fun _ => true) [0]) 0 ≠ true := by
  decide

end LexiNorm.EditionContext
