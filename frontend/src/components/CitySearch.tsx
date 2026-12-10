import { useState, type FormEvent } from 'react'

interface CitySearchProps {
  onSearch: (city: string) => void
  isLoading: boolean
  placeholder?: string
  buttonLabel?: string
}

export function CitySearch({
  onSearch,
  isLoading,
  placeholder = 'Enter city name (e.g., London, Berlin, Tokyo)...',
  buttonLabel = 'Search',
}: CitySearchProps) {
  const [city, setCity] = useState('')

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = city.trim()
    if (!trimmed) {
      return
    }
    onSearch(trimmed)
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-3 sm:flex-row">
      <input
        type="text"
        value={city}
        onChange={(e) => setCity(e.target.value)}
        placeholder={placeholder}
        aria-label="City name"
        className="flex-1 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-slate-900 shadow-sm placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-500/20"
        disabled={isLoading}
      />
      <button
        type="submit"
        disabled={isLoading || !city.trim()}
        className="rounded-lg bg-sky-600 px-6 py-2.5 font-medium text-white shadow-sm transition hover:bg-sky-700 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {isLoading ? 'Searching...' : buttonLabel}
      </button>
    </form>
  )
}
