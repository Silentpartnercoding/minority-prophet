/-
  `lake exe copycollapse RECEIPTS.json`

  Generic receipt lists only: `{"items":[{"id","parents"}]}` or a bare array of
  those objects. AMEP packets and Agent WEX observations are normalized by
  `python -m provenance.copy_collapse`, which calls the same parent walk.
  The count is `CollapseReport.independentRootCount`, checked against
  `rootSet.card` by the theorems in `CopyCollapse.lean`.
-/
import Lean.Data.Json
import MinorityProphetCore.CopyCollapse

open Lean MinorityProphet

def jsonParents (j : Json) : Except String (List String) :=
  match j.getObjVal? "parents" with
  | .error _ => pure []
  | .ok v => do
      let arr ← v.getArr?
      arr.toList.mapM Json.getStr?

def jsonReceipt (j : Json) : Except String Receipt := do
  let idv ← j.getObjVal? "id"
  let id ← idv.getStr?
  if id == "" then throw "receipt id must be non-empty"
  let parents ← jsonParents j
  pure ⟨id, parents⟩

def jsonReceipts (j : Json) : Except String (List Receipt) := do
  let arr ←
    match j.getArr? with
    | .ok arr => pure arr
    | .error _ => do
        let items ← j.getObjVal? "items"
        items.getArr?
  arr.toList.mapM jsonReceipt

def main (args : List String) : IO UInt32 := do
  if args.isEmpty then
    IO.eprintln "usage: lake exe copycollapse RECEIPTS.json ..."
    return 2
  let mut first := true
  for path in args do
    if args.length > 1 then
      if !first then
        IO.println ""
      first := false
      IO.println s!"file: {path}"
    let text ← IO.FS.readFile path
    match Json.parse text >>= jsonReceipts >>= collapseReport with
    | .error e =>
        IO.eprintln s!"error: {e}"
        return 1
    | .ok rep =>
        IO.print (formatReport rep)
  return 0
