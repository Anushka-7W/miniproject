import { useState } from 'react';
import { adminApi } from '../api/adminApi.js';
import { useAdmin } from './AdminContext.jsx';
import { useLoader } from './hooks.js';
import PropertyDialog from './PropertyDialog.jsx';
import PropertyForm from './PropertyForm.jsx';
import { Badge, Card, EngagementBadge, ErrorNote, Loading, PageHead, money } from './ui.jsx';

const EMPTY = {
  q: '', location: '', availability: '', property_type: '', bedrooms: '', furnished: '',
  amenity: '', min_rent: '', max_rent: '', engagement: '',
};

const ENGAGEMENT = [
  ['free', 'Not engaged'], ['any', 'Engaged (any)'], ['engaged', 'One agent'],
  ['shared', 'Shared by 2+ agents'], ['at_capacity', 'At capacity'],
];

function Select({ label, value, onChange, options }) {
  return (
    <select className="select" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{label}</option>
      {options.map((o) => <option key={o} value={o}>{o}</option>)}
    </select>
  );
}

export default function Properties() {
  const { user } = useAdmin();
  const isAdmin = user && user.role === 'admin';
  const [form, setForm] = useState(EMPTY);
  const [applied, setApplied] = useState(EMPTY);
  const [selected, setSelected] = useState(null);
  const [adding, setAdding] = useState(false);
  const [flash, setFlash] = useState('');
  const facets = useLoader(() => adminApi.facets(), []);
  const list = useLoader(() => adminApi.properties({ ...applied, limit: 200 }), [applied]);

  const set = (k) => (v) => setForm((f) => ({ ...f, [k]: v }));
  const f = facets.data;
  const d = list.data;

  function submit(e) {
    e.preventDefault();
    setApplied(form);
  }

  function added(res) {
    setAdding(false);
    setFlash(`Added ${res.number}${res.recommendable ? ' - clients can now be matched to it.' : ' - saved (not recommendable while it is not Available).'}`);
    facets.reload();
    list.reload();
    setTimeout(() => setFlash(''), 6000);
  }

  return (
    <>
      <PageHead title="Properties"
        sub={d ? `${d.total} properties${d.total > d.items.length ? ` (showing first ${d.items.length}, refine filters)` : ''}` : ''}>
        {isAdmin && <button className="btn primary" onClick={() => setAdding(true)}>+ Add property</button>}
      </PageHead>

      {flash && <div className="notice" role="status" style={{ marginBottom: 12 }}>{flash}</div>}

      <form className="bar" onSubmit={submit}>
        <input className="input" placeholder="Search ref, apartment, owner, notes" value={form.q}
          onChange={(e) => set('q')(e.target.value)} aria-label="Search properties" />
        {f && (
          <>
            <Select label="Locality" value={form.location} onChange={set('location')} options={f.locations} />
            <Select label="Availability" value={form.availability} onChange={set('availability')} options={f.availability} />
            <Select label="Type" value={form.property_type} onChange={set('property_type')} options={f.property_types} />
            <Select label="Bedrooms" value={form.bedrooms} onChange={set('bedrooms')} options={f.bedrooms.map(String)} />
            <Select label="Furnishing" value={form.furnished} onChange={set('furnished')} options={f.furnished} />
            <Select label="Amenity" value={form.amenity} onChange={set('amenity')} options={f.amenities} />
          </>
        )}
        <select className="select" aria-label="Engagement" value={form.engagement}
          onChange={(e) => set('engagement')(e.target.value)}>
          <option value="">Any engagement</option>
          {ENGAGEMENT.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <input className="input" type="number" min="0" placeholder="Min rent" value={form.min_rent}
          onChange={(e) => set('min_rent')(e.target.value)} style={{ maxWidth: 130 }} />
        <input className="input" type="number" min="0" placeholder="Max rent" value={form.max_rent}
          onChange={(e) => set('max_rent')(e.target.value)} style={{ maxWidth: 130 }} />
        <button className="btn primary">Search</button>
      </form>

      <ErrorNote message={facets.error || list.error} />

      <Card>
        {list.loading && !d ? <Loading /> : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Ref</th><th>Locality</th><th>Type</th><th>BHK/Bath</th><th>Rent</th>
                  <th>Furnishing</th><th>Parking</th><th>Availability</th><th>Metro</th><th>Agent</th><th>Engagement</th>
                </tr>
              </thead>
              <tbody>
                {d?.items.length === 0 && <tr><td colSpan="11" className="muted">No properties match</td></tr>}
                {d?.items.map((p) => (
                  <tr key={p.number} className="click" onClick={() => setSelected(p.number)}>
                    <td>{p.number}</td>
                    <td>{p.location}</td>
                    <td>{p.property_type}</td>
                    <td>{p.bedrooms}/{p.bathrooms}</td>
                    <td>{money(p.rent)}</td>
                    <td>{p.furnished}</td>
                    <td>{p.parking}</td>
                    <td><Badge tone={p.availability === 'Available' ? 'ok' : 'warn'}>{p.availability}</Badge></td>
                    <td>{p.nearest_metro} {p.metro_distance_km ?? ''} km</td>
                    <td>{p.agent_id}</td>
                    <td><EngagementBadge engagement={p.engagement} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {selected && <PropertyDialog number={selected} onClose={() => setSelected(null)} />}
      {adding && <PropertyForm onClose={() => setAdding(false)} onAdded={added} />}
    </>
  );
}