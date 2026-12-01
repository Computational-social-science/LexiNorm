import Lean

namespace LexiNorm

def positives (values : List Bool) : Nat :=
  (values.filter id).length

def paired (pairs : List (Bool × Bool)) (left right : Bool) : Nat :=
  (pairs.filter fun row => row.1 == left && row.2 == right).length

theorem pairedCountIdentity (pairs : List (Bool × Bool)) :
    positives (pairs.map Prod.fst) + paired pairs false true =
      positives (pairs.map Prod.snd) + paired pairs true false := by
  induction pairs with
  | nil => rfl
  | cons pair rest ih =>
    obtain ⟨left, right⟩ := pair
    cases left <;> cases right <;>
      simp [positives, paired, List.filter, Nat.add_assoc, Nat.add_left_comm,
        Nat.add_comm] at * <;> omega

def retained (structuralAllowed passesVeto : Bool) : Bool :=
  structuralAllowed && passesVeto

theorem retainedRequiresStructural (structuralAllowed passesVeto : Bool)
    (selected : retained structuralAllowed passesVeto = true) :
    structuralAllowed = true := by
  cases structuralAllowed <;> simp [retained] at *

/-- Each position denotes one distinct normalized document, with its hit count. -/
def documentFrequency : List Nat → Nat
  | [] => 0
  | n :: rest => (if n = 0 then 0 else 1) + documentFrequency rest

theorem repeatWithinDocument (before after : List Nat) (first more : Nat) :
    documentFrequency (before ++ (first + 1) :: after) =
    documentFrequency (before ++ (first + 1 + more) :: after) := by
  induction before with
  | nil =>
    have positive : first + 1 + more ≠ 0 := by omega
    simp_all [documentFrequency]
  | cons n rest ih => simp [documentFrequency, ih]

def contextVeto (leftClosed rightClosed leftOpen rightOpen : Nat) : Prop :=
  (2 ≤ leftClosed ∨ 2 ≤ rightClosed) ∧ leftOpen = 0 ∧ rightOpen = 0

theorem openAttestationBlocksVeto (lc rc lo ro : Nat) (h : 0 < lo ∨ 0 < ro) :
    ¬ contextVeto lc rc lo ro := by
  intro veto
  obtain ⟨_, hl, hr⟩ := veto
  omega

theorem sparseContextsPreserveDecision (lc rc lo ro : Nat) (hl : lc < 2) (hr : rc < 2) :
    ¬ contextVeto lc rc lo ro := by
  intro veto
  obtain ⟨evidence, _, _⟩ := veto
  omega

end LexiNorm
