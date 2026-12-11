# FoilPulse data contract

A docket is an immutable sequence of observed rounds. Each round records the number of eligible witness and control positions and the marks observed in each arm. A sealed docket carries a digest over its ordered records. A reviewer attaches a digest-matched clearance before physical preparation.

A specimen has a left and right face. Each face has a backing serial, a measured width, and an impression identifier. Intact preparation produces one package containing both faces. Split preparation produces one package for each face. Preparation is fixed for a docket after its first successful stage operation.

A reader has a name, an aperture mode, and a width limit. A receipt records the request, reader, requested face, physical package, visible face, and journal sequence. Request identifiers are idempotent when the full request is repeated. A backing hold is a durable custody entry. Reconciliation checks package identity, reader fit, journal linkage, and the ordering between a hold and a receipt.

## Desk operations

`register` takes a docket name, label, and optional rational alpha. All docket-specific operations send the docket name as `run`. `observe` takes a `rounds` array. Each round provides the round and fixture identifiers, two active slot counts, and two mark counts. `seal` freezes the list. `approve` accepts that seal digest with a reviewer identifier and a note.

`load` takes a `specimens` array. Each specimen carries a specimen ID and both face records. `claim` supplies a reader, specimen, face and a caller-owned request ID. `issued` looks up that request ID. The `events`, `receipts`, and `observations` operations can be paged using their returned `after` field. Journal pages can retain `through` while paging a stable range.
