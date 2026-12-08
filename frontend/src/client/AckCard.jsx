export default function AckCard({ name }) {
  const first = (name || '').trim().split(/\s+/)[0] || 'there';
  return (
    <section className="ack" role="status">
      <div className="ack-head">
        <span className="ack-tick" aria-hidden="true">&#10003;</span>
        <div>
          <h3>Your details have been shared with our team</h3>
          <p>Thank you, {first}. An agent will be assigned to you and will be in touch with you shortly.</p>
        </div>
      </div>
      <ol className="ack-steps">
        <li className="done"><span>1</span>Requirements received</li>
        <li><span>2</span>Agent assigned</li>
        <li><span>3</span>Agent contacts you</li>
      </ol>
    </section>
  );
}