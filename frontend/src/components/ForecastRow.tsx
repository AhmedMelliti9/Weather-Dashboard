import {
  describeWeatherCode,
  getWeatherIcon,
  type ForecastDay,
} from '../api/weather'

interface ForecastRowProps {
  day: ForecastDay
}

export function ForecastRow({ day }: ForecastRowProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
      <div className="flex items-center gap-3">
        <span aria-hidden="true" className="text-2xl">
          {getWeatherIcon(day.weather_code)}
        </span>
        <div>
          <p className="font-medium text-slate-900">{day.date}</p>
          <p className="text-sm text-slate-600">
            {describeWeatherCode(day.weather_code)} (Code {day.weather_code})
          </p>
        </div>
      </div>
      <div className="text-right">
        <span className="font-semibold text-slate-900">
          {day.temp_max.toFixed(1)}°C
        </span>
        <span className="mx-1.5 text-slate-400">/</span>
        <span className="text-slate-600">{day.temp_min.toFixed(1)}°C</span>
      </div>
    </div>
  )
}
