// Package plan constructs immutable metadata for one Create or owned Update.
//
// The application supplies request context and separately checked observation
// and binding records. Constructors compare exact targets and resource identity,
// and retain preconditions without granting dispatch authority. A target, owner
// marker, or current absence alone does not prove ownership or historical NO_EFFECT.
//
// Record references are opaque and must resolve to immutable content in a future
// store. This package does not choose canonical bytes, digest/signature suites,
// or verify trust, freshness, active Operation, K13 migration or admission profile.
// It has no I/O, credentials, clock, Guard decision or AuthorizedCommand. Executor
// must accept a separately verified capability, never an ActionPlan directly.
package plan
