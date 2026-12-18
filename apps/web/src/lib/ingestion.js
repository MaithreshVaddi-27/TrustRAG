export function isIndexing(doc) {
  const status = doc?.ingestion_status || doc?.status
  return status === 'pending' || status === 'processing'
}
