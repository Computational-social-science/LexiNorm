import Lean

namespace SpellingMigration

-- Each pair records whether the old and new outputs match one reference.
def tally (predicate : Bool × Bool → Bool) : List (Bool × Bool) → Int
  | [] => 0
  | row :: rows => (if predicate row then 1 else 0) + tally predicate rows

def oldCorrect (rows : List (Bool × Bool)) : Int := tally Prod.fst rows
def newCorrect (rows : List (Bool × Bool)) : Int := tally Prod.snd rows
def oldOnly (rows : List (Bool × Bool)) : Int := tally (fun row => row.1 && !row.2) rows
def newOnly (rows : List (Bool × Bool)) : Int := tally (fun row => row.2 && !row.1) rows

theorem pairedDelta (rows : List (Bool × Bool)) :
    newCorrect rows - oldCorrect rows = newOnly rows - oldOnly rows := by
  induction rows with
  | nil => rfl
  | cons row rows ih =>
    rcases row with ⟨oldMatch, newMatch⟩
    unfold newCorrect oldCorrect newOnly oldOnly at *
    cases oldMatch <;> cases newMatch <;> simp [tally] <;> omega

theorem noninferiorIffDiscordant (rows : List (Bool × Bool)) :
    oldCorrect rows ≤ newCorrect rows ↔ oldOnly rows ≤ newOnly rows := by
  have paired := pairedDelta rows
  omega

end SpellingMigration
