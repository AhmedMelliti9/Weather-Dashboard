import { useState } from 'react'

import {
  fetchCityWeather,
  WeatherApiError,
  type WeatherResponse,
} from './api/weather'
import { CitySearch } from './components/CitySearch'
import { ForecastRow } from './components/ForecastRow'
import { WeatherCard } from './components/WeatherCard'

export function App() {
  const [searchedCity, setSearchedCity] = useState('')
  const [weather, setWeather] = useState<WeatherResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(false)

  async function handleSearch(city: string) {
    setIsLoading(true)
    setError(null)
    setSearchedCity(city)

    try {
      const result = await fetchCityWeather(city)
      setWeather(result)
    } catch (err) {
      setWeather(null)
      if (err instanceof WeatherApiError) {
        setError(err.message)
      } else {
        setError('Weather service temporarily unavailable')
      }
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-100 px-4 py-10 text-slate-900">
      <main className="mx-auto max-w-3xl space-y-6">
        <header className="space-y-1">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            Logistics Weather Dashboard
          </h1>
          <p className="text-sm text-slate-600">
            Check current weather conditions and 5-day forecasts for dispatch
            routing.
          </p>
        </header>

        <CitySearch onSearch={handleSearch} isLoading={isLoading} />

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-rose-200 bg-rose-50 px-5 py-4 text-rose-900"
          >
            <p className="font-semibold">Unable to load weather data</p>
            <p className="mt-1 text-sm">{error}</p>
          </div>
        )}

        {weather && (
          <>
            <WeatherCard
              city={searchedCity}
              current={weather.data.current}
              source={weather.source}
              ageSeconds={weather.age_seconds}
            />

            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h3 className="mb-4 text-lg font-semibold text-slate-900">
                5-Day Forecast
              </h3>
              <div className="space-y-2.5">
                {weather.data.forecast.map((day) => (
                  <ForecastRow key={day.date} day={day} />
                ))}
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  )
}

export default App
