// Synthetic tracks for exploring playback without a server.
const routes = [
  ['DAL482', -23, 15, 124, 8400, 245],
  ['UAL217', 9, 24, 198, 11200, 280],
  ['SWA903', 21, -13, 304, 6700, 220],
  ['AAL156', -11, -23, 25, 9500, 260],
  ['JBU625', -8, 4, 298, 3200, 190, 'departure'],
  ['ASA731', 14, 6, 64, 4800, 210, 'departure'],
  ['UAL804', -26, -6, 86, 5800, 230],
  ['FFT312', 5, -12, 154, 4100, 200, 'departure']
];

export function makeSample() {
  return Array.from({ length: 121 }, (_, time) => {
    const aircraft = {};
    for (const [callsign, x, y, heading, altitude, speed, role = 'arrival'] of routes) {
      const angle = heading * Math.PI / 180;
      const distance = time * speed / 3600;
      const rate = role === 'arrival' ? -600 : 900;
      aircraft[callsign] = {
        callsign, role, status: role === 'arrival' ? 'inbound' : 'climbing',
        x_nm: x + Math.sin(angle) * distance, y_nm: y + Math.cos(angle) * distance,
        altitude_ft: altitude + rate * time / 60, vertical_rate_fpm: rate,
        heading_deg: heading, speed_kt: speed
      };
    }
    return {
      time, tick_id: time, sample: true,
      state: { aircraft, time_sec: time, weather: { wind_dir_deg: 280, wind_speed_kt: 8 },
        airport: { active_runway: '09', default_range_nm: 80, display_center: { x_nm: 0, y_nm: 0 } } },
      conflicts: [], predicted_conflicts: [], actions: [], decision_points: []
    };
  });
}
