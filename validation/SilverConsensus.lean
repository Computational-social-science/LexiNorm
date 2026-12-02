import Lean

namespace LexiNorm.SilverConsensus

structure Ballot where
  sourceQualified : Bool
  historical : Bool
  masked : Option Bool
  instructionA : Option Bool
  instructionB : Option Bool

def eligible (b : Ballot) : Bool :=
  b.sourceQualified && (b.masked == some b.historical) &&
    (b.instructionA == some b.historical) && (b.instructionB == some b.historical)

theorem requiresQualifiedSourceAndThreeAlignedVotes (b : Ballot) :
    eligible b = true ↔
      b.sourceQualified = true ∧ b.masked = some b.historical ∧
        b.instructionA = some b.historical ∧ b.instructionB = some b.historical := by
  simp [eligible, and_assoc]

theorem cannotSealWithAbsentMaskedVote (b : Ballot) (absent : b.masked = none) :
    eligible b = false := by
  simp [eligible, absent]

end LexiNorm.SilverConsensus
