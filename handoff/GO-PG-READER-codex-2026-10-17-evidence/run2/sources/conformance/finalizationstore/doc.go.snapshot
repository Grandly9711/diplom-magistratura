// Package finalizationstore supplies reusable tests for a WitnessFinalizationReader.
// Adapter tests explicitly invoke Run with an isolated Factory; import performs
// no I/O, schema initialization, enrollment or runtime wiring. Seeds contain
// exact Effect journals, not prebuilt aggregates. Inspect is a separate privileged
// oracle for every fixture-owned record and the raw lease metadata.
//
// The suite exercises the port directly and through the application query,
// including current-key inspection after expiry, stale keys and impersonation,
// closed work, detached snapshots, read errors and reopened clients. It observes
// one application-to-port call, not the adapter's internal SQL/transport calls.
// Seeded pending/completed states represent possible recovery observations;
// there is no finalization writer or COMMIT fault injection in this package.
//
// The included test-only mutex factory uses synthetic principals and lease state.
// Passing it validates scenario sensitivity, not authentication credentials,
// database transactions, trusted time, crash durability, crypto or C5 release.
// A real factory must connect its actual adapter and privileged independent
// inspection; replacing the runtime read with a fixture model proves nothing
// about PostgreSQL. Production schema, enrollment and FK/lock maps remain open.
package finalizationstore
