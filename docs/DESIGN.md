# FoilPulse design

The service keeps observation intake, physical preparation, reader capability, receiving, and reconciliation as separate packages. SQLite provides the durable journal and transaction boundary. Every mutating operation writes its state row and its journal entry inside the same immediate transaction.

The CLI and HTTP desk invoke the same routing table. A restart opens the same SQLite tables and can replay a request by its docket and request identifier. The receiving receipt contains the actual physical faces included in the package, so downstream reconciliation can inspect the package footprint independently from the selected view.

The ordinary workflow is register, observe, seal, approve, load, mount, stage, and claim. The automatic workflow is register, observe, seal, load, mount, auto-stage, and claim: `assess` computes an exact hypergeometric tail over the independent rounds, and `auto-stage` prepares the loaded originals without a reviewer signature once the sealed tail is within the docket alpha. Both preparation routes write the same staging table; the `basis` column distinguishes `manual` from `auto` and records the exact statistical tail for automatic preparation. Reconciliation treats an automatic stage as provenant from the sealed digest rather than a reviewer clearance. Backing holds are enforced against the full package footprint, so a held backing blocks a new issue even when the recipient's requested face is a different panel. Reconciliation is available at any point after a staged docket; a hold is attached to a backing serial and remains part of the custody history.

The implementation uses only Python's standard library. It supports local in-memory checks through the CLI and shared on-disk state through the HTTP desk.
