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

/-- One row per distinct normalized document. The first Boolean records
    a closed sequence with its anchor; the second records its closed token. -/
theorem anchoredDFBound (docs : List (Bool × Bool))
    (contained : ∀ d ∈ docs, d.1 = true → d.2 = true) :
    positives (docs.map Prod.fst) ≤ positives (docs.map Prod.snd) := by
  induction docs with
  | nil => simp [positives]
  | cons d rest ih =>
    have tail : ∀ p ∈ rest, p.1 = true → p.2 = true := by
      intro p hp
      exact contained p (List.mem_cons_of_mem _ hp)
    have bound := ih tail
    have hd := contained d (by simp)
    obtain ⟨a, b⟩ := d
    cases a <;> cases b <;> simp [positives] at * <;> omega

theorem scarceClosedTokenPrecludesVeto (lc rc lo ro tokenDF : Nat)
    (left : lc ≤ tokenDF) (right : rc ≤ tokenDF) (scarce : tokenDF < 2) :
    ¬ contextVeto lc rc lo ro :=
  sparseContextsPreserveDecision lc rc lo ro (by omega) (by omega)

theorem anchoredProtectionImpliesTermProtection (lc rc lo ro tokenDF : Nat)
    (left : lc ≤ tokenDF) (right : rc ≤ tokenDF) (veto : contextVeto lc rc lo ro) :
    2 ≤ tokenDF := by
  obtain ⟨h, _, _⟩ := veto
  omega

example : 2 ≤ (2 : Nat) ∧ ¬ contextVeto 0 0 0 0 :=
  ⟨by decide, sparseContextsPreserveDecision 0 0 0 0 (by decide) (by decide)⟩

/-- Pairs give output and reference space-run lengths at aligned offsets
    of a common non-space sequence, including the leading and trailing gap. -/
def spaceError : List (Nat × Nat) → Nat
  | [] => 0
  | (a, b) :: rest => (a - b) + (b - a) + spaceError rest

theorem zeroSpaceError (gaps : List (Nat × Nat)) :
    spaceError gaps = 0 ↔ ∀ p ∈ gaps, p.1 = p.2 := by
  induction gaps with
  | nil => simp [spaceError]
  | cons head rest ih =>
    obtain ⟨a, b⟩ := head
    constructor
    · intro hz p hp
      simp only [spaceError] at hz
      rcases List.mem_cons.mp hp with h | h
      · subst p
        change a = b
        omega
      · exact ih.mp (by omega) p h
    · intro h
      have hab : a = b := h (a, b) (by simp)
      have tail : spaceError rest = 0 := ih.mpr (fun p hp => h p (List.mem_cons_of_mem _ hp))
      simp [spaceError, hab, tail]

end LexiNorm
