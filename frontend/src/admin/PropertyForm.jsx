import { useEffect, useState } from 'react';
import { adminApi } from '../api/adminApi.js';
import { ErrorNote, Loading } from './ui.jsx';

const BLANK = {
  apartment: '', property_type: '', bedrooms: '', bathrooms: '', area_sqft: '', floor: '',
  rent: '', deposit: '', negotiable: false, location: '', furnished: '', parking: 'None',
  pet_friendly: false, availability: 'Available', nearest_metro: '', metro_distance_km: '',
  amenities: [], agent_id: '', owner_ref: '', internal_notes: '',
};

const grid = { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 12 };

function Field({ label, id, children }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children}
    </div>
  );
}

export default function PropertyForm({ onClose, onAdded }) {
  const [opts, setOpts] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [f, setF] = useState(BLANK);
  const [custom, setCustom] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    adminApi.propertyOptions().then(setOpts).catch((e) => setLoadError(e.message));
  }, []);

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const set = (k) => (e) => {
    const v = e.target.type === 'checkbox' ? e.target.checked : e.target.value;
    setF((x) => ({ ...x, [k]: v }));
  };

  const toggleAmenity = (a) =>
    setF((x) => ({
      ...x,
      amenities: x.amenities.some((y) => y.toLowerCase() === a.toLowerCase())
        ? x.amenities.filter((y) => y.toLowerCase() !== a.toLowerCase())
        : [...x.amenities, a],
    }));

  function addCustom() {
    const a = custom.trim();
    if (a && !f.amenities.some((y) => y.toLowerCase() === a.toLowerCase())) {
      setF((x) => ({ ...x, amenities: [...x.amenities, a] }));
    }
    setCustom('');
  }

  async function submit(e) {
    e.preventDefault();
    setError('');
    const required = [
      ['apartment', 'Apartment number'], ['property_type', 'Property type'], ['location', 'Locality'],
      ['furnished', 'Furnishing'], ['bedrooms', 'Bedrooms'], ['bathrooms', 'Bathrooms'],
      ['area_sqft', 'Area'], ['floor', 'Floor'], ['rent', 'Rent'], ['deposit', 'Deposit'],
    ];
    const missing = required.filter(([k]) => String(f[k]).trim() === '').map(([, l]) => l);
    if (missing.length) return setError(`Please fill in: ${missing.join(', ')}.`);
    const hasMetro = f.nearest_metro.trim() !== '';
    const hasDist = String(f.metro_distance_km).trim() !== '';
    if (hasMetro !== hasDist) return setError('Give both the nearest metro and its distance, or leave both empty.');

    const body = {
      apartment: f.apartment.trim(),
      property_type: f.property_type,
      bedrooms: Number(f.bedrooms),
      bathrooms: Number(f.bathrooms),
      area_sqft: Number(f.area_sqft),
      floor: Number(f.floor),
      rent: Number(f.rent),
      negotiable: f.negotiable,
      location: f.location.trim(),
      deposit: Number(f.deposit),
      pet_friendly: f.pet_friendly,
      furnished: f.furnished,
      parking: f.parking,
      amenities: f.amenities,
      availability: f.availability,
      nearest_metro: f.nearest_metro.trim(),
      metro_distance_km: hasDist ? Number(f.metro_distance_km) : null,
      owner_ref: f.owner_ref.trim(),
      internal_notes: f.internal_notes.trim(),
      agent_id: f.agent_id,
    };

    setBusy(true);
    try {
      const res = await adminApi.addProperty(body);
      onAdded(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const amenityChoices = opts
    ? [...new Set([...opts.amenities, ...f.amenities])].sort((a, b) => a.localeCompare(b))
    : [];

  return (
    <div className="modal-back" onClick={onClose} role="presentation">
      <div className="modal" role="dialog" aria-modal="true" aria-label="Add property"
        style={{ maxWidth: 760 }} onClick={(e) => e.stopPropagation()}>
        <div className="acard-head">
          <h2>Add property{opts ? ` (next ref ${opts.next_number})` : ''}</h2>
          <button className="btn small" type="button" onClick={onClose}>Close</button>
        </div>

        {!opts && !loadError && <Loading />}
        <ErrorNote message={loadError} />

        {opts && (
          <form onSubmit={submit} style={{ display: 'grid', gap: 14 }}>
            <div style={grid}>
              <Field label="Locality *" id="pf-loc">
                <input id="pf-loc" className="input" list="pf-locs" value={f.location} onChange={set('location')}
                  placeholder="Pick or type a new one" maxLength={60} />
                <datalist id="pf-locs">{opts.locations.map((l) => <option key={l} value={l} />)}</datalist>
              </Field>
              <Field label="Apartment / unit no. *" id="pf-apt">
                <input id="pf-apt" className="input" value={f.apartment} onChange={set('apartment')} maxLength={30} />
              </Field>
              <Field label="Property type *" id="pf-type">
                <select id="pf-type" className="select" value={f.property_type} onChange={set('property_type')}>
                  <option value="">Select</option>
                  {opts.property_types.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </Field>
              <Field label="Availability" id="pf-av">
                <select id="pf-av" className="select" value={f.availability} onChange={set('availability')}>
                  {opts.availability.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </Field>
            </div>

            <div style={grid}>
              <Field label="Bedrooms (BHK) *" id="pf-bed">
                <input id="pf-bed" className="input" type="number" min="1" max="10" value={f.bedrooms} onChange={set('bedrooms')} />
              </Field>
              <Field label="Bathrooms *" id="pf-bath">
                <input id="pf-bath" className="input" type="number" min="1" max="10" value={f.bathrooms} onChange={set('bathrooms')} />
              </Field>
              <Field label="Area (sq ft) *" id="pf-area">
                <input id="pf-area" className="input" type="number" min="50" value={f.area_sqft} onChange={set('area_sqft')} />
              </Field>
              <Field label="Floor (0 = ground) *" id="pf-floor">
                <input id="pf-floor" className="input" type="number" min="0" max="100" value={f.floor} onChange={set('floor')} />
              </Field>
            </div>

            <div style={grid}>
              <Field label="Monthly rent (Rs.) *" id="pf-rent">
                <input id="pf-rent" className="input" type="number" min="1000" value={f.rent} onChange={set('rent')} />
              </Field>
              <Field label="Security deposit (Rs.) *" id="pf-dep">
                <input id="pf-dep" className="input" type="number" min="0" value={f.deposit} onChange={set('deposit')} />
              </Field>
              <Field label="Furnishing *" id="pf-furn">
                <select id="pf-furn" className="select" value={f.furnished} onChange={set('furnished')}>
                  <option value="">Select</option>
                  {opts.furnishing.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </Field>
              <Field label="Parking" id="pf-park">
                <select id="pf-park" className="select" value={f.parking} onChange={set('parking')}>
                  {opts.parking.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </Field>
            </div>

            <div style={{ display: 'flex', gap: 20, flexWrap: 'wrap' }}>
              <label style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                <input type="checkbox" checked={f.pet_friendly} onChange={set('pet_friendly')} /> Pet friendly
              </label>
              <label style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                <input type="checkbox" checked={f.negotiable} onChange={set('negotiable')} /> Rent negotiable
              </label>
            </div>

            <div style={grid}>
              <Field label="Nearest metro" id="pf-metro">
                <input id="pf-metro" className="input" list="pf-metros" value={f.nearest_metro}
                  onChange={set('nearest_metro')} maxLength={60} />
                <datalist id="pf-metros">{opts.metros.map((m) => <option key={m} value={m} />)}</datalist>
              </Field>
              <Field label="Distance to metro (km)" id="pf-dist">
                <input id="pf-dist" className="input" type="number" min="0" max="50" step="0.1"
                  value={f.metro_distance_km} onChange={set('metro_distance_km')} />
              </Field>
              <Field label="Listed agent" id="pf-agent">
                <select id="pf-agent" className="select" value={f.agent_id} onChange={set('agent_id')}>
                  <option value="">None</option>
                  {opts.agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                </select>
              </Field>
              <Field label="Owner ref (optional)" id="pf-own">
                <input id="pf-own" className="input" value={f.owner_ref} onChange={set('owner_ref')} maxLength={30} />
              </Field>
            </div>

            <div>
              <p className="muted small" style={{ marginBottom: 6 }}>Amenities (tap to select)</p>
              <div className="chips-inline">
                {amenityChoices.map((a) => {
                  const on = f.amenities.some((y) => y.toLowerCase() === a.toLowerCase());
                  return (
                    <button key={a} type="button" className="btn small" aria-pressed={on}
                      style={on ? { background: 'var(--navy)', borderColor: 'var(--navy)', color: '#fff' } : undefined}
                      onClick={() => toggleAmenity(a)}>
                      {a}
                    </button>
                  );
                })}
              </div>
              <div className="bar" style={{ marginTop: 8 }}>
                <input className="input" placeholder="Add another amenity" value={custom} maxLength={40}
                  onChange={(e) => setCustom(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addCustom(); } }} />
                <button type="button" className="btn small" onClick={addCustom}>Add</button>
              </div>
            </div>

            <Field label="Internal notes (staff only, never shown to clients)" id="pf-notes">
              <textarea id="pf-notes" className="textarea" rows={2} maxLength={300}
                value={f.internal_notes} onChange={set('internal_notes')} />
            </Field>

            <ErrorNote message={error} />
            <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
              <button type="button" className="btn" onClick={onClose}>Cancel</button>
              <button className="btn primary" disabled={busy}>{busy ? 'Saving...' : 'Add property'}</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}