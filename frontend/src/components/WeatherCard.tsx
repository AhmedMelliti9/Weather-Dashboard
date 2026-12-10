import {
  describeWeatherCode,
  formatDataAge,
  type CurrentWeather,
  type WeatherSource,
} from '../api/weather'

interface WeatherCardProps {
  city: string
  current: CurrentWeather
  source: WeatherSource
  ageSeconds: number
}

const SOURCE_LABELS: Record<WeatherSource, { label: string; badgeClass: string }> = {
  api: {
    label: 'Fresh from API',
    badgeClass: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  },
  cache: {
    label: 'Cached',
    badgeClass: 'bg-sky-100 text-sky-800 border-sky-200',
  },
  stale_cache: {
    label: 'Stale Cache',
    badgeClass: 'bg-amber-100 text-amber-900 border-amber-300',
  },
}

export function WeatherCard({
  city,
  current,
  source,
  ageSeconds,
}: WeatherCardProps) {
  const sourceMeta = SOURCE_LABELS[source]
  const ageText = formatDataAge(ageSeconds)
  const ageSentence =
    source === 'stale_cache'
      ? `Showing cached data from ${ageText}`
      : ageSeconds < 60
        ? 'Updated just now'
        : `Updated ${ageText}`

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      {source === 'stale_cache' && (
        <div
          role="alert"
          className="mb-4 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900"
        >
          Fresh weather data could not be retrieved from the external service.
          Showing the most recent cached forecast instead.
        </div>
      )}

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold text-slate-900">{city}</h2>
          <p className="mt-1 text-sm text-slate-500">{ageSentence}</p>
        </div>

        <span
          className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${sourceMeta.badgeClass}`}
        >
          {sourceMeta.label}
        </span>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-lg bg-slate-50 p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Temperature
          </p>
          <p className="mt-1 text-3xl font-bold text-slate-900">
            {current.temperature.toFixed(1)}°C
          </p>
        </div>

        <div className="rounded-lg bg-slate-50 p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Conditions
          </p>
          <p className="mt-1 text-lg font-semibold text-slate-900">
            {describeWeatherCode(current.weather_code)}
          </p>
          <p className="text-xs text-slate-500">Code: {current.weather_code}</p>
        </div>

        <div className="rounded-lg bg-slate-50 p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Wind Speed
          </p>
          <p className="mt-1 text-3xl font-bold text-slate-900">
            {current.wind_speed.toFixed(1)}{' '}
            <span className="text-base font-normal text-slate-600">km/h</span>
          </p>
        </div>
      </div>
    </section>
  )
}
