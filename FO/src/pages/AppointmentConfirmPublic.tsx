import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

const API_BASE = (import.meta.env.VITE_API_URL || '/api').replace(/\/$/, '');

type ConfirmPayload = { ok?: boolean; message?: string };

/** Email confirmation links land here; we call the public API to finalize the booking. */
export default function AppointmentConfirmPublic() {
  const [params] = useSearchParams();
  const token = (params.get('token') || '').trim();
  const [state, setState] = useState<'loading' | 'done' | 'error'>('loading');
  const [message, setMessage] = useState('');

  useEffect(() => {
    if (!token || token.length < 8) {
      setState('error');
      setMessage('This confirmation link is invalid or incomplete.');
      return;
    }

    const url = `${API_BASE}/public/appointments/confirm?format=json&token=${encodeURIComponent(token)}`;

    fetch(url, {
      method: 'GET',
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    })
      .then(async (res) => {
        const raw = await res.text();
        let data: ConfirmPayload | null = null;
        try {
          data = JSON.parse(raw) as ConfirmPayload;
        } catch {
          setState('error');
          setMessage(
            'Confirmation could not reach the API (got a web page instead of JSON). ' +
              'Ensure your site proxies /api to the backend, or set VITE_API_URL to your API origin when building the frontend.',
          );
          return;
        }
        if (data.ok) {
          setState('done');
          setMessage(data.message || 'Your appointment is confirmed.');
        } else {
          setState('error');
          setMessage(data.message || 'We could not confirm this appointment.');
        }
      })
      .catch(() => {
        setState('error');
        setMessage('Could not reach the server. Please try the link again in a few minutes.');
      });
  }, [token]);

  const title =
    state === 'loading'
      ? 'Confirming your appointment'
      : state === 'done'
        ? 'Appointment confirmed'
        : 'Could not confirm';

  const color = state === 'done' ? '#059669' : state === 'error' ? '#dc2626' : '#374151';

  return (
    <div
      style={{
        maxWidth: 520,
        margin: '48px auto',
        padding: 24,
        fontFamily: 'Arial, sans-serif',
        lineHeight: 1.5,
      }}
    >
      <h1 style={{ color, fontSize: '1.5rem', marginBottom: 12 }}>{title}</h1>
      <p style={{ color: '#4b5563', margin: 0 }}>
        {state === 'loading' ? 'Please wait…' : message}
      </p>
      {state === 'error' ? (
        <p style={{ color: '#6b7280', marginTop: 16, fontSize: '0.9rem' }}>
          You can also open the chat where you booked and reply <strong>YES</strong> to confirm.
        </p>
      ) : null}
    </div>
  );
}
