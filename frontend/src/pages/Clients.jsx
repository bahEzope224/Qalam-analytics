import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Topbar from '../components/layout/Topbar';
import DataTable from '../components/tables/DataTable';
import { useApi } from '../hooks/useApi';
import { createClient, deleteClient, fetchClients, updateClient } from '../services/api';

const EMPTY_CLIENT = { name: '', contact_email: '' };
const fieldStyle = {
  padding: 'var(--space-3)', border: '1px solid var(--color-border)',
  borderRadius: 'var(--radius-md)', background: 'var(--color-bg-card)',
  color: 'var(--color-text-primary)',
};

export default function Clients() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState('');
  const { data: clients, loading, error, refetch } = useApi(
    () => fetchClients(search),
    [search],
  );

  const columns = [
    { key: 'name', label: 'Client' },
    { key: 'contact_email', label: 'Contact', render: value => value || '—' },
    { key: 'sites_count', label: 'Sites', render: value => value ?? 0 },
    {
      key: 'actions', label: 'Actions', render: (_, client) => (
        <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
          <button type="button" aria-label={`Modifier ${client.name}`} onClick={(event) => {
            event.stopPropagation();
            setForm({ ...client, contact_email: client.contact_email || '' });
            setFormError('');
          }}>Modifier</button>
          <button type="button" aria-label={`Supprimer ${client.name}`} onClick={(event) => {
            event.stopPropagation();
            handleDelete(client);
          }}>Supprimer</button>
        </div>
      ),
    },
  ];

  async function handleSubmit(event) {
    event.preventDefault();
    setSaving(true);
    setFormError('');
    const payload = {
      name: form.name.trim(),
      contact_email: form.contact_email.trim() || null,
    };
    try {
      if (form.id) await updateClient(form.id, payload);
      else await createClient(payload);
      setForm(null);
      refetch();
    } catch (requestError) {
      setFormError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(client) {
    if (!window.confirm(`Supprimer le client « ${client.name} » ? Ses sites seront détachés.`)) return;
    try {
      await deleteClient(client.id);
      refetch();
    } catch (requestError) {
      window.alert(`Suppression impossible : ${requestError.message}`);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100%' }}>
      <Topbar title="Clients" />
      <main style={{ padding: 'var(--space-8)', flex: 1 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'end', gap: 'var(--space-4)', marginBottom: 'var(--space-6)' }}>
          <div>
            <h2 style={{ margin: '0 0 var(--space-1)' }}>Clients gérés</h2>
            <p style={{ margin: 0, color: 'var(--color-text-secondary)' }}>{clients?.length ?? 0} client(s)</p>
          </div>
          <button type="button" onClick={() => { setForm({ ...EMPTY_CLIENT }); setFormError(''); }}
            style={{ padding: 'var(--space-3) var(--space-4)', border: 0, borderRadius: 'var(--radius-md)', background: 'var(--color-primary)', color: '#fff', cursor: 'pointer' }}>
            + Ajouter un client
          </button>
        </div>

        <label style={{ display: 'block', maxWidth: 420, marginBottom: 'var(--space-5)' }}>
          <span style={{ display: 'block', marginBottom: 'var(--space-2)', fontSize: 'var(--text-sm)' }}>Rechercher un client</span>
          <input aria-label="Rechercher un client" value={search} onChange={event => setSearch(event.target.value)} style={{ ...fieldStyle, width: '100%' }} />
        </label>

        {error && <p role="alert" style={{ color: 'var(--color-status-error)' }}>Impossible de charger les clients : {error}</p>}
        <section style={{ padding: 'var(--space-5)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-lg)', background: 'var(--color-bg-card)' }}>
          <DataTable columns={columns} rows={clients ?? []} loading={loading} emptyMsg="Aucun client" onRowClick={client => navigate(`/clients/${client.id}`)} />
        </section>

        {form && (
          <div role="dialog" aria-modal="true" aria-labelledby="client-form-title" style={{ position: 'fixed', inset: 0, zIndex: 9999, display: 'grid', placeItems: 'center', padding: 'var(--space-4)', background: 'rgba(0,0,0,.5)' }}>
            <form onSubmit={handleSubmit} style={{ width: 440, maxWidth: '100%', display: 'flex', flexDirection: 'column', gap: 'var(--space-4)', padding: 'var(--space-6)', borderRadius: 'var(--radius-lg)', background: 'var(--color-bg-card)' }}>
              <h3 id="client-form-title" style={{ margin: 0 }}>{form.id ? 'Modifier le client' : 'Ajouter un client'}</h3>
              <label>Nom
                <input aria-label="Nom du client" required value={form.name} onChange={event => setForm({ ...form, name: event.target.value })} style={{ ...fieldStyle, width: '100%', marginTop: 'var(--space-2)' }} />
              </label>
              <label>Email de contact
                <input aria-label="Email de contact" type="email" value={form.contact_email} onChange={event => setForm({ ...form, contact_email: event.target.value })} style={{ ...fieldStyle, width: '100%', marginTop: 'var(--space-2)' }} />
              </label>
              {formError && <p role="alert" style={{ margin: 0, color: 'var(--color-status-error)' }}>{formError}</p>}
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 'var(--space-3)' }}>
                <button type="button" onClick={() => setForm(null)}>Annuler</button>
                <button type="submit" disabled={saving}>{saving ? 'Enregistrement…' : form.id ? 'Enregistrer' : 'Ajouter'}</button>
              </div>
            </form>
          </div>
        )}
      </main>
    </div>
  );
}
