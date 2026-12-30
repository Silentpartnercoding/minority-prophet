/-
  Executable copy-collapse.

  `Defs.rootsOf` walks recorded parents. A claim with empty parents is its own
  root; a claim with parents contributes only `rootsOf` of those parents.
  `Defs.rootSet` is the set of parentless claims. `Copy.addCopy_rootSet` shows
  that attaching a recorded copy does not change that set, so
  `(rootSet ·).card` is the number of independent roots after copy-collapse.

  `RootIdentity.clique_indep_one` is the same answer when dependence inside one
  lineage is total: an independent set has size at most 1. `path_indep_two` is
  why this check does not take the transitive closure of a non-parent relation.
  A path of witnesses with no recorded parent edges stays several roots.

  The list function below is that walk on receipt ids. A parent id that is not
  itself a receipt is a materialized source root, the same move
  `provenance/graph.py` makes for `read_from`. Fuel is one plus the number of
  receipt ids and parent references, and each cache miss consumes one unit, so
  a finite DAG finishes. A cycle or an exhausted bound returns `none` and is
  not reported as a count.

  This file does not score confidence and does not update a belief.
-/
import Mathlib.Data.Fintype.Card
import MinorityProphetCore.Counterexamples
import MinorityProphetCore.RootIdentity

namespace MinorityProphet

variable {n : ℕ}

/-- Parentless claims are exactly the root set, so the count is `n`. -/
theorem parentless_root_card (W : World n) (h : ∀ i, W.parents i = ∅) :
    (rootSet W).card = n := by
  have huniv : rootSet W = Finset.univ := by
    ext i
    constructor
    · intro _
      exact Finset.mem_univ i
    · intro _
      rw [rootSet, Finset.mem_filter]
      exact ⟨Finset.mem_univ i, h i⟩
  rw [huniv, Finset.card_fin]

/-- One recorded copy does not change the number of roots. This is
`Copy.addCopy_rootSet` in cardinal form, and it is `copy_invariance`'s count. -/
theorem addCopy_root_card (W : World n) (c : Fin n) :
    (rootSet (addCopy W c)).card = (rootSet W).card := by
  rw [addCopy_rootSet]
  exact Finset.card_map (castEmb n)

def loneRoot : World 1 where
  parents := fun _ => ∅
  assert := fun _ => true
  acyclic := by intro i j hj; simp at hj

/-- Four recorded copies of one root. Five claims, one member of `rootSet`. -/
def fiveCopies : World 5 :=
  addCopy (addCopy (addCopy (addCopy loneRoot (0 : Fin 1)) (0 : Fin 2)) (0 : Fin 3)) (0 : Fin 4)

theorem five_copies_one_root : (rootSet fiveCopies).card = 1 := by
  unfold fiveCopies
  rw [addCopy_root_card, addCopy_root_card, addCopy_root_card, addCopy_root_card]
  exact parentless_root_card loneRoot (by intro i; simp [loneRoot])

/-- Five claims, no recorded parents: five roots. Head-counting and root-counting agree. -/
theorem five_roots_five :
    (rootSet (flatWorld (fun _ : Fin 5 => true))).card = 5 :=
  parentless_root_card _ (by intro i; simp [flatWorld])

def twoRoots : World 2 where
  parents := fun _ => ∅
  assert := fun _ => true
  acyclic := by intro i j hj; simp at hj

/-- Two roots, then two further copies of the first and one of the second. -/
def mixedCopies : World 5 :=
  addCopy (addCopy (addCopy twoRoots (0 : Fin 2)) (0 : Fin 3)) (1 : Fin 4)

theorem mixed_collapses_to_two : (rootSet mixedCopies).card = 2 := by
  unfold mixedCopies
  rw [addCopy_root_card, addCopy_root_card, addCopy_root_card]
  exact parentless_root_card twoRoots (by intro i; simp [twoRoots])

/-- Inside one lineage the independent-set bound is 1, which is the copy-collapse
count of `fiveCopies`. The carriers differ on purpose: the clique is
`RootIdentity.cliqueDep`, and the count it cannot exceed is `rootSet.card`. -/
theorem one_lineage_independent_set_at_most_copy_count
    {S : Finset (Fin 3)}
    (hS : MinorityProphetCore.RootIdentity.Independent
      MinorityProphetCore.RootIdentity.cliqueDep S) :
    S.card ≤ (rootSet fiveCopies).card := by
  have h1 : (rootSet fiveCopies).card = 1 := five_copies_one_root
  have hS' : S.card ≤ 1 := MinorityProphetCore.RootIdentity.clique_indep_one hS
  omega

/-- The path `0—1—2` is not one root. Transitive closure would report 1;
`path_indep_two` reports an independent set of size 2. Copy-collapse merges
only recorded parents, so it does not apply that closure. -/
theorem path_endpoints_are_not_one_root :
    MinorityProphetCore.RootIdentity.Independent
      MinorityProphetCore.RootIdentity.pathDep ({0, 2} : Finset (Fin 3)) ∧
    ({0, 2} : Finset (Fin 3)).card = 2 :=
  ⟨MinorityProphetCore.RootIdentity.path_indep_two,
   MinorityProphetCore.RootIdentity.path_indep_card⟩

/-! ## Receipt walk

The same recursion as `rootsOf`, on strings, so a JSON checker can run it.
-/

structure Receipt where
  id : String
  parents : List String
  deriving Repr, BEq, DecidableEq

def fuelFor (rs : List Receipt) : Nat :=
  rs.foldl (fun n r => n + 1 + r.parents.length) 1

def firstDuplicate : List Receipt → Option String
  | [] => none
  | r :: rest =>
    if rest.any (fun s => s.id == r.id) then some r.id
    else firstDuplicate rest

def addGroup (groups : List (String × List String)) (root item : String) :
    List (String × List String) :=
  match groups with
  | [] => [(root, [item])]
  | (r, items) :: rest =>
    if r == root then (r, items ++ [item]) :: rest
    else (r, items) :: addGroup rest root item

def addAll (groups : List (String × List String)) (item : String) (roots : List String) :
    List (String × List String) :=
  roots.foldl (fun g root => addGroup g root item) groups

mutual
def rootsGo (rs : List Receipt) (fuel : Nat) (stack : List String)
    (cache : List (String × List String)) (id : String) :
    Option (List (String × List String) × List String) :=
  match fuel with
  | 0 => none
  | fuel + 1 =>
    match cache.find? (fun e => e.1 == id) with
    | some e => some (cache, e.2)
    | none =>
      if stack.any (fun s => s == id) then none
      else
        match rs.find? (fun r => r.id == id) with
        | none => some ((id, [id]) :: cache, [id])
        | some r =>
          if r.parents.isEmpty then
            some ((id, [id]) :: cache, [id])
          else
            match collect rs fuel (id :: stack) cache r.parents [] with
            | none => none
            | some (cache', acc) =>
              let roots := acc.eraseDups
              some ((id, roots) :: cache', roots)
termination_by (fuel, 0)

def collect (rs : List Receipt) (fuel : Nat) (stack : List String)
    (cache : List (String × List String)) (ps : List String) (acc : List String) :
    Option (List (String × List String) × List String) :=
  match ps with
  | [] => some (cache, acc)
  | p :: rest =>
    match rootsGo rs fuel stack cache p with
    | none => none
    | some (cache', roots) =>
      collect rs fuel stack cache' rest (acc ++ roots)
termination_by (fuel, ps.length + 1)
end

structure CollapseReport where
  inputCount : Nat
  independentRootCount : Nat
  groups : List (String × List String)
  deriving Repr, BEq

def collapseGroups (rs : List Receipt) : Option (List (String × List String)) :=
  List.foldlM (m := Option)
    (fun groups r =>
      match rootsGo rs (fuelFor rs) [] [] r.id with
      | none => none
      | some (_, roots) => some (addAll groups r.id roots))
    [] rs

def collapseReport (rs : List Receipt) : Except String CollapseReport :=
  match firstDuplicate rs with
  | some id => .error s!"duplicate receipt id: {id}"
  | none =>
    match collapseGroups rs with
    | none => .error "derivation cycle, or the parent walk exceeded its bound"
    | some groups =>
      .ok {
        inputCount := rs.length
        independentRootCount := groups.length
        groups := groups
      }

def formatReport (rep : CollapseReport) : String :=
  let body := rep.groups.foldl (init := "") fun acc g =>
    acc ++ s!"- root: {g.1}\n  items: {String.intercalate ", " g.2}\n"
  s!"input_count: {rep.inputCount}\nindependent_root_count: {rep.independentRootCount}\ngroups:\n{body}"

def fiveExternal : List Receipt :=
  [⟨"c1", ["src"]⟩, ⟨"c2", ["src"]⟩, ⟨"c3", ["src"]⟩, ⟨"c4", ["src"]⟩, ⟨"c5", ["src"]⟩]

def fiveDistinct : List Receipt :=
  [⟨"a", []⟩, ⟨"b", []⟩, ⟨"c", []⟩, ⟨"d", []⟩, ⟨"e", []⟩]

def mixedReceipts : List Receipt :=
  [⟨"a1", ["A"]⟩, ⟨"a2", ["A"]⟩, ⟨"a3", ["A"]⟩, ⟨"b1", ["B"]⟩, ⟨"b2", ["B"]⟩]

/-- The receipt encoding of `fiveCopies`: the root is one of the five claims. -/
def chainReceipts : List Receipt :=
  [⟨"r0", []⟩, ⟨"c1", ["r0"]⟩, ⟨"c2", ["r0"]⟩, ⟨"c3", ["r0"]⟩, ⟨"c4", ["r0"]⟩]

def mustCount (rs : List Receipt) (n : Nat) : IO Unit := do
  match collapseReport rs with
  | .error e => throw <| IO.userError e
  | .ok rep =>
    if rep.independentRootCount != n || rep.inputCount != rs.length then
      throw <| IO.userError s!"got {rep.inputCount} items, {rep.independentRootCount} roots"

def mustGroups (rs : List Receipt) (want : List (String × List String)) : IO Unit := do
  match collapseReport rs with
  | .error e => throw <| IO.userError e
  | .ok rep =>
    if rep.groups != want then
      throw <| IO.userError s!"groups {repr rep.groups}"

-- Five receipts, one materialized source: one root.
#eval mustCount fiveExternal 1

-- Five parentless receipts: five roots.
#eval mustCount fiveDistinct 5

-- Three copies of A and two of B: two roots.
#eval mustCount mixedReceipts 2

-- The `addCopy` chain, as receipts: five claims, one root.
#eval mustCount chainReceipts 1

#eval mustGroups fiveExternal [("src", ["c1", "c2", "c3", "c4", "c5"])]

#eval mustGroups mixedReceipts [("A", ["a1", "a2", "a3"]), ("B", ["b1", "b2"])]

#eval mustGroups chainReceipts [("r0", ["r0", "c1", "c2", "c3", "c4"])]

def cycleReceipts : List Receipt :=
  [⟨"a", ["b"]⟩, ⟨"b", ["a"]⟩]

def mustRefuseCycle : IO Unit := do
  match collapseReport cycleReceipts with
  | .ok _ => throw <| IO.userError "a cycle was counted"
  | .error _ => pure ()

#eval mustRefuseCycle

end MinorityProphet
