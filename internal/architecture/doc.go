// Package architecture contains repository architecture checks run by go test.
// It has no runtime authority. The checks inspect source imports, including
// nested conformance modules, and reject dependencies outside the accepted
// package boundaries; they do not prove runtime credential or protocol safety.
package architecture
