import Lean

namespace LexiNorm.IndependentGaps

/-- Space counts at an offset of the common non-space sequence. -/
structure Site where
  original : Nat
  target : Nat
  replacement : Nat
  admitted : Bool

/-- Each position can be copied or changed once using its admitted action. -/
inductive Exact : List Site → Prop where
  | nil : Exact []
  | copy (s : Site) (tail : List Site) :
      s.original = s.target → Exact tail → Exact (s :: tail)
  | change (s : Site) (tail : List Site) :
      s.admitted = true → s.replacement = s.target → Exact tail → Exact (s :: tail)

theorem exact_iff_covered (sites : List Site) :
    Exact sites ↔ ∀ s ∈ sites, s.original = s.target ∨
      (s.admitted = true ∧ s.replacement = s.target) := by
  induction sites with
  | nil => simp [Exact.nil]
  | cons s tail ih =>
    constructor
    · intro h item member
      cases h with
      | copy _ _ same rest =>
        rcases List.mem_cons.mp member with eq | ht
        · subst item; exact Or.inl same
        · exact ih.mp rest item ht
      | change _ _ allowed emits rest =>
        rcases List.mem_cons.mp member with eq | ht
        · subst item; exact Or.inr ⟨allowed, emits⟩
        · exact ih.mp rest item ht
    · intro covered
      have rest : Exact tail := ih.mpr (fun item h => covered item (List.mem_cons_of_mem _ h))
      rcases covered s (by simp) with same | changed
      · exact .copy s tail same rest
      · exact .change s tail changed.1 changed.2 rest

end LexiNorm.IndependentGaps
