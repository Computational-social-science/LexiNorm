import Lean

namespace LexiNorm.CandidateCeiling

structure Proposal where
  start : Nat
  stop : Nat
  replacement : List Char

/-- A legal selection emits the specified text from an original source suffix.
Each edit consumes a positive span beginning at the current source position. -/
inductive Legal (pool : List Proposal) : Nat → List Char → List Char → Prop where
  | done (position : Nat) : Legal pool position [] []
  | copy {position head source output} :
      Legal pool (position + 1) source output →
      Legal pool position (head :: source) (head :: output)
  | edit {position source output} (proposal : Proposal) :
      proposal ∈ pool → proposal.start = position → proposal.start < proposal.stop →
      proposal.stop - proposal.start ≤ source.length →
      Legal pool proposal.stop (source.drop (proposal.stop - proposal.start)) output →
      Legal pool position source (proposal.replacement ++ output)

/-- Exact target matching by source- and target-suffix recursion. Fuel bounds
source progress, so the initial source length suffices even for deletions. -/
def search (pool : List Proposal) : Nat → Nat → List Char → List Char → Bool
  | 0, _, source, target => decide (source = [] ∧ target = [])
  | fuel + 1, position, source, target =>
      decide (source = [] ∧ target = []) ||
      (match source, target with
       | head :: rest, first :: tail =>
           decide (head = first) && search pool fuel (position + 1) rest tail
       | _, _ => false) ||
      pool.any (fun proposal =>
        let width := proposal.stop - proposal.start
        let emitted := proposal.replacement.length
        decide (proposal.start = position ∧ proposal.start < proposal.stop ∧
          width ≤ source.length ∧ target.take emitted = proposal.replacement) &&
          search pool fuel proposal.stop (source.drop width) (target.drop emitted))

theorem searchSound (pool : List Proposal) (fuel position : Nat) (source target : List Char)
    (found : search pool fuel position source target = true) : Legal pool position source target := by
  induction fuel generalizing position source target with
  | zero =>
      simp only [search, decide_eq_true_eq] at found
      obtain ⟨rfl, rfl⟩ := found
      exact .done position
  | succ fuel ih =>
      simp only [search, Bool.or_eq_true, Bool.and_eq_true, decide_eq_true_eq,
        List.any_eq_true] at found
      rcases found with (⟨rfl, rfl⟩ | copied) | ⟨proposal, member, valid, rest⟩
      · exact .done position
      · cases source with
        | nil => simp at copied
        | cons head source =>
          cases target with
          | nil => simp at copied
          | cons first target =>
            simp only [Bool.and_eq_true, decide_eq_true_eq] at copied
            obtain ⟨rfl, rest⟩ := copied
            exact .copy (ih _ _ _ rest)
      · obtain ⟨start, advances, fits, targetPrefix⟩ := valid
        have assembled := List.take_append_drop proposal.replacement.length target
        rw [targetPrefix] at assembled
        rw [← assembled]
        exact .edit proposal member start advances fits (ih _ _ _ rest)

theorem searchComplete {pool : List Proposal} {position : Nat} {source target : List Char}
    (legal : Legal pool position source target) (fuel : Nat) (enough : source.length ≤ fuel) :
    search pool fuel position source target = true := by
  induction legal generalizing fuel with
  | done position => cases fuel <;> simp [search]
  | @copy position head source output _ ih =>
      cases fuel with
      | zero => simp at enough
      | succ fuel =>
          have fits : source.length ≤ fuel := by simpa using enough
          simp [search, ih fuel fits]
  | @edit position source output proposal member start advances fits _ ih =>
      have positive : 0 < proposal.stop - proposal.start := Nat.sub_pos_of_lt advances
      cases fuel with
      | zero => omega
      | succ fuel =>
          have remaining : (source.drop (proposal.stop - proposal.start)).length ≤ fuel := by
            rw [List.length_drop]
            omega
          have takeReplacement : (proposal.replacement ++ output).take proposal.replacement.length =
              proposal.replacement := by simp
          have dropReplacement : (proposal.replacement ++ output).drop proposal.replacement.length =
              output := by simp
          simp only [search, Bool.or_eq_true, List.any_eq_true, Bool.and_eq_true, decide_eq_true_eq]
          exact Or.inr ⟨proposal, member, ⟨start, advances, fits, takeReplacement⟩,
            by rw [dropReplacement]; exact ih fuel remaining⟩

/-- The literal-target recurrence accepts exactly the outputs of legal selections. -/
theorem exactReachability (pool : List Proposal) (source target : List Char) :
    search pool source.length 0 source target = true ↔ Legal pool 0 source target :=
  ⟨searchSound pool source.length 0 source target, fun legal =>
    searchComplete legal source.length (Nat.le_refl _)⟩

theorem legalMonotone {pool larger : List Proposal}
    (included : ∀ proposal, proposal ∈ pool → proposal ∈ larger)
    {position : Nat} {source target : List Char} (legal : Legal pool position source target) :
    Legal larger position source target := by
  induction legal with
  | done position => exact .done position
  | copy _ ih => exact .copy ih
  | edit proposal member start advances fits _ ih =>
      exact .edit proposal (included proposal member) start advances fits ih

/-- Adding proposals cannot remove an attainable output. -/
theorem reachabilityMonotone {pool larger : List Proposal}
    (included : ∀ proposal, proposal ∈ pool → proposal ∈ larger)
    (source target : List Char) (found : search pool source.length 0 source target = true) :
    search larger source.length 0 source target = true :=
  (exactReachability larger source target).mpr
    (legalMonotone included ((exactReachability pool source target).mp found))

/-- The empty selection preserves every literal source. -/
theorem unchangedReachable (pool : List Proposal) (source : List Char) :
    search pool source.length 0 source source = true := by
  apply (exactReachability pool source source).mpr
  have copies (position : Nat) : Legal pool position source source := by
    induction source generalizing position with
    | nil => exact .done position
    | cons _ _ ih => exact .copy (ih (position + 1))
  exact copies 0

end LexiNorm.CandidateCeiling
