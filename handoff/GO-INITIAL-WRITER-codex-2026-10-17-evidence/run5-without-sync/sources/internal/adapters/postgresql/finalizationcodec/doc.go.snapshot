// Package finalizationcodec materializes one versioned PostgreSQL JSONB read
// document into existing application/domain values. A future SQL adapter must
// supply an authorized, consistent primary read; this codec performs no I/O,
// authentication, lease renewal, signature verification or dispatch. It rebuilds
// private Plan/Effect values through constructors and exact journal replay,
// rejecting malformed data without returning a usable prefix. Callers still
// apply WitnessFinalizationQueryService's context and completion checks.
package finalizationcodec
