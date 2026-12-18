import { ClaimInspector } from '@/components/workbench/ClaimInspector'

export function ClaimsTab({ analysis }) {
  const abstained =
    analysis.status === 'abstained' || analysis.reliability?.status === 'ABSTAINED'

  return (
    <div className="space-y-4">
      {abstained && (
        <div className="lx-message" role="status">
          <span>
            The generated draft was checked against the evidence, but the final
            answer was withheld. These verdicts apply to the draft, not to the
            abstention message.
          </span>
        </div>
      )}
      {analysis.claimsUnavailable ? (
        <p role="alert" className="lx-message lx-message--alarm">Claim records could not be loaded.</p>
      ) : (
        <ClaimInspector claims={analysis.claims || []} evidence={analysis.evidenceUnavailable ? undefined : analysis.evidence} />
      )}
    </div>
  )
}
