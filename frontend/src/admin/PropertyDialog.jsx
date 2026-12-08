import { useEffect } from 'react';
import { adminApi } from '../api/adminApi.js';
import { useLoader } from './hooks.js';
import { ErrorNote, KV, Loading, money } from './ui.jsx';

export default function PropertyDialog({ number, onClose }) {
  const { data: p, error, loading } = useLoader(() => adminApi.property(number), [number]);

  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  let rows = [];
  if (p) {
    rows = [
      ['Reference', p.number],
      ['Apartment #', p.apartment],
      ['Type', p.property_type],
      ['Locality', p.location],
      ['Bedrooms', p.bedrooms],
      ['Bathrooms', p.bathrooms],
      ['Area (sq ft)', p.area_sqft],
      ['Floor', p.floor],
      ['Rent', money(p.rent)],
      ['Negotiable', p.negotiable ? 'Yes' : 'No'],
      ['Deposit', money(p.deposit)],
      ['Pet friendly', p.pet_friendly ? 'Yes' : 'No'],
      ['Furnishing', p.furnished],
      ['Parking', p.parking],
      ['Amenities', (p.amenities || []).join(', ')],
      ['Availability', p.availability],
      ['Nearest metro', `${p.nearest_metro || '-'} (${p.metro_distance_km ?? '?'} km, approx.)`],
      ['Owner ref', p.owner_ref],
      ['Agent responsible', `${p.agent_name || '-'} ${p.agent_id}`],
      ['Internal notes', p.internal_notes],
      ['Data source', p.data_source + (p.is_sample_data ? ' (synthetic, not a real listing)' : '')],
      ['Recommended in', (p.recommended_in || []).join(', ') || '-'],
      ...Object.entries(p.extras || {}),
    ];
  }

  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={`Property ${number}`}
        onClick={(e) => e.stopPropagation()}>
        <h2 style={{ marginBottom: 10 }}>Property {number}</h2>
        {loading && !p && <Loading />}
        <ErrorNote message={error} />
        {p && <KV rows={rows} />}
        <p style={{ marginTop: 14 }}><button className="btn" onClick={onClose}>Close</button></p>
      </div>
    </div>
  );
}