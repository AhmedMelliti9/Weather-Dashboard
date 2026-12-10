import { useState } from 'react'

import {
  fetchCityWeather,
  WeatherApiError,
  type WeatherResponse,
} from './api/weather'
import { CitySearch } from './components/CitySearch'
import { ForecastRow } from './components/ForecastRow'
import { WeatherCard } from './components/WeatherCard'

interface CityState {
  city: string
  weather: WeatherResponse | null
  error: string | null
  isLoading: boolean
}

const INITIAL_CITY_STATE: CityState = {
  city: '',
  weather: null,
  error: null,
  isLoading: false,
}

export function App() {
  const [primary, setPrimary] = useState<CityState>(INITIAL_CITY_STATE)
  const [secondary, setSecondary] = useState<CityState>(INITIAL_CITY_STATE)

  async function loadCity(
    city: string,
    refresh: boolean,
    setter: React.Dispatch<React.SetStateAction<CityState>>,
  ) {
    setter((prev) => ({
      ...prev,
      city,
      error: null,
      isLoading: true,
    }))

    try {
      const result = await fetchCityWeather(city, refresh)
      setter({
        city,
        weather: result,
        error: null,
        isLoading: false,
      })
    } catch (err) {
      setter({
        city,
        weather: null,
        error:
          err instanceof WeatherApiError
            ? err.message
            : 'Weather service temporarily unavailable',
        isLoading: false,
      })
    }
  }

  const tempDelta =
    primary.weather && secondary.weather
      ? secondary.weather.data.current.temperature -
        primary.weather.data.current.temperature
      : null

  const windDelta =
    primary.weather && secondary.weather
      ? secondary.weather.data.current.wind_speed -
        primary.weather.data.current.wind_speed
      : null

  return (
    <div className="min-h-screen bg-slate-100 px-4 py-10 text-slate-900">
      <main className="mx-auto max-w-5xl space-y-8">
        <header className="space-y-1">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            Logistics Weather Dashboard
          </h1>
          <p className="text-sm text-slate-600">
            Check current weather conditions and 5-day forecasts for dispatch
            routing.
          </p>
        </header>

        <CitySearch
          onSearch={(city) => loadCity(city, false, setPrimary)}
          isLoading={primary.isLoading}
        />

        {primary.error && (
          <div
            role="alert"
            className="rounded-xl border border-rose-200 bg-rose-50 px-5 py-4 text-rose-900"
          >
            <p className="font-semibold">Unable to load weather data</p>
            <p className="mt-1 text-sm">{primary.error}</p>
          </div>
        )}

        {primary.weather && (
          <>
            <section className="space-y-4">
              <div
                className={
                  secondary.weather || secondary.error
                    ? 'grid grid-cols-1 gap-6 lg:grid-cols-2'
                    : ''
                }
              >
                <WeatherCard
                  city={primary.city}
                  subtitle={secondary.weather ? 'Primary City' : undefined}
                  current={primary.weather.data.current}
                  source={primary.weather.source}
                  ageSeconds={primary.weather.age_seconds}
                  onRefresh={() => loadCity(primary.city, true, setPrimary)}
                  isRefreshing={primary.isLoading}
                />

                {secondary.weather && (
                  <WeatherCard
                    city={secondary.city}
                    subtitle="Comparison City"
                    current={secondary.weather.data.current}
                    source={secondary.weather.source}
                    ageSeconds={secondary.weather.age_seconds}
                    onRefresh={() =>
                      loadCity(secondary.city, true, setSecondary)
                    }
                    isRefreshing={secondary.isLoading}
                    onClear={() => setSecondary(INITIAL_CITY_STATE)}
                  />
                )}

                {secondary.error && (
                  <div
                    role="alert"
                    className="flex flex-col justify-between rounded-xl border border-rose-200 bg-rose-50 px-5 py-4 text-rose-900"
                  >
                    <div>
                      <p className="font-semibold">
                        Comparison city error ({secondary.city})
                      </p>
                      <p className="mt-1 text-sm">{secondary.error}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setSecondary(INITIAL_CITY_STATE)}
                      className="mt-3 self-start text-xs font-medium underline"
                    >
                      Dismiss
                    </button>
                  </div>
                )}
              </div>

              {tempDelta !== null && windDelta !== null && (
                <div className="rounded-xl border border-sky-200 bg-sky-50 px-5 py-3 text-sm text-sky-900">
                  <span className="font-semibold">Route Comparison:</span>{' '}
                  {secondary.city} is{' '}
                  <span className="font-medium">
                    {Math.abs(tempDelta).toFixed(1)}°C{' '}
                    {tempDelta >= 0 ? 'warmer' : 'cooler'}
                  </span>{' '}
                  and has{' '}
                  <span className="font-medium">
                    {Math.abs(windDelta).toFixed(1)} km/h{' '}
                    {windDelta >= 0 ? 'stronger' : 'lighter'} wind
                  </span>{' '}
                  than {primary.city}.
                </div>
              )}
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h3 className="mb-4 text-lg font-semibold text-slate-900">
                Compare With Another City
              </h3>
              <CitySearch
                onSearch={(city) => loadCity(city, false, setSecondary)}
                isLoading={secondary.isLoading}
                placeholder="Enter secondary city to compare..."
                buttonLabel="Compare"
              />
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h3 className="mb-4 text-lg font-semibold text-slate-900">
                5-Day Forecast — {primary.city}
              </h3>
              <div className="space-y-2.5">
                {primary.weather.data.forecast.map((day) => (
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
