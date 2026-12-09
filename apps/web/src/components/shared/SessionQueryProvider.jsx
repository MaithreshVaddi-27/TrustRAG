import { useState } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useAuthStore } from '@/store/authStore'

function SessionCache({ children }) {
  const [client] = useState(() => new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 2 * 60 * 1000,
        // The API layer already retries eligible reads.
        retry: 0,
        refetchOnWindowFocus: false,
      },
      mutations: { retry: 0 },
    },
  }))
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>
}

export default function SessionQueryProvider({ children }) {
  const { sessionVersion } = useAuthStore()
  // Replace the cache and its consumers together. Late work from the previous
  // session can only write to its old client.
  return <SessionCache key={sessionVersion}>{children}</SessionCache>
}
