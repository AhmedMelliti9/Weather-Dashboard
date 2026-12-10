export type WeatherSource = 'api' | 'cache' | 'stale_cache'

export interface CurrentWeather {
  temperature: number
  wind_speed: number
  weather_code: number
}

export interface ForecastDay {
  date: string
  weather_code: number
  temp_max: number
  temp_min: number
}

export interface WeatherData {
  current: CurrentWeather
  forecast: ForecastDay[]
}

export interface WeatherResponse {
  data: WeatherData
  source: WeatherSource
  age_seconds: number
}

export class WeatherApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'WeatherApiError'
    this.status = status
  }
}

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') || 'http://localhost:8000'

export async function fetchCityWeather(
  city: string,
  refresh = false,
): Promise<WeatherResponse> {
  const trimmed = city.trim()
  if (!trimmed) {
    throw new WeatherApiError('Please enter a city name.', 400)
  }

  const params = new URLSearchParams({ city: trimmed })
  if (refresh) {
    params.set('refresh', 'true')
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/weather?${params.toString()}`)
  } catch {
    throw new WeatherApiError(
      'Unable to reach the weather backend service.',
      503,
    )
  }

  if (!response.ok) {
    let detail = 'Weather service temporarily unavailable'
    try {
      const body = (await response.json()) as { detail?: string }
      if (body.detail) {
        detail = body.detail
      }
    } catch {
      // Keep default message when error body is not JSON
    }
    throw new WeatherApiError(detail, response.status)
  }

  return (await response.json()) as WeatherResponse
}

const WEATHER_CODE_LABELS: Record<number, string> = {
  0: 'Clear sky',
  1: 'Mainly clear',
  2: 'Partly cloudy',
  3: 'Overcast',
  45: 'Fog',
  48: 'Depositing rime fog',
  51: 'Light drizzle',
  53: 'Moderate drizzle',
  55: 'Dense drizzle',
  61: 'Slight rain',
  63: 'Moderate rain',
  65: 'Heavy rain',
  71: 'Slight snow',
  73: 'Moderate snow',
  75: 'Heavy snow',
  80: 'Slight rain showers',
  81: 'Moderate rain showers',
  82: 'Violent rain showers',
  95: 'Thunderstorm',
  96: 'Thunderstorm with hail',
  99: 'Heavy thunderstorm with hail',
}

export function describeWeatherCode(code: number): string {
  return WEATHER_CODE_LABELS[code] ?? `Weather code ${code}`
}

const WEATHER_CODE_ICONS: Record<number, string> = {
  0: '☀️',
  1: '🌤️',
  2: '⛅',
  3: '☁️',
  45: '🌫️',
  48: '🌫️',
  51: '🌦️',
  53: '🌦️',
  55: '🌦️',
  61: '🌧️',
  63: '🌧️',
  65: '🌧️',
  71: '❄️',
  73: '❄️',
  75: '❄️',
  80: '🌧️',
  81: '🌧️',
  82: '🌧️',
  95: '⛈️',
  96: '⛈️',
  99: '⛈️',
}

export function getWeatherIcon(code: number): string {
  return WEATHER_CODE_ICONS[code] ?? '🌡️'
}

export function formatDataAge(ageSeconds: number): string {
  if (ageSeconds < 60) {
    return 'just now'
  }
  const minutes = Math.floor(ageSeconds / 60)
  if (minutes < 60) {
    return `${minutes} ${minutes === 1 ? 'minute' : 'minutes'} ago`
  }
  const hours = Math.floor(minutes / 60)
  if (hours < 24) {
    return `${hours} ${hours === 1 ? 'hour' : 'hours'} ago`
  }
  const days = Math.floor(hours / 24)
  return `${days} ${days === 1 ? 'day' : 'days'} ago`
}
