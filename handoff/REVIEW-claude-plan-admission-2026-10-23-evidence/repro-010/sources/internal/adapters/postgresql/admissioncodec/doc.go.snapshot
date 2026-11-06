// Package admissioncodec encodes versioned plan-admission digest inputs.
// Admission adapters and conformance checks use the same ordered UTF-8 fields
// as PostgreSQL 007. Framing distinguishes NULL from empty text and counts bytes.
// It authenticates nothing: authority, field selection and fixed domains belong
// to the admission API. Invalid domains/UTF-8 fail without producing bytes.
package admissioncodec
