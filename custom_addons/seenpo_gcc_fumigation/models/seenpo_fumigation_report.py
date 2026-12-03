# Copyright 2026 Bao Thinh Software - Tuan Huynh
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models, tools


class SeenpoFumigationReport(models.Model):
    """Fumigation analysis report (read-only SQL view).

    Works like ``sale.report``: one row per container line of a certificate,
    so accountants can list / filter / pivot every container of every
    shipment. Certificates without container lines (road, pallet, air, or
    old records that only used the legacy ``container_no`` text field) still
    get exactly one row, so no certificate is ever missing from the report.

    Measures:
      * ``certificate_count`` - weighted (1 / number of rows of the
        certificate) so that summing it in pivot/graph gives the real number
        of certificates, not the number of containers.
      * ``container_count``  - 1 per row that has a container number.
    """
    _name = 'seenpo.fumigation.report'
    _description = 'Fumigation Analysis Report'
    _auto = False
    _rec_name = 'name'
    _order = 'fumigation_date desc, certificate_id desc, sequence, id'

    # ------------------------------------------------------------------
    # Certificate (shipment) information
    # ------------------------------------------------------------------
    certificate_id = fields.Many2one('seenpo.fumigation.certificate', string='Certificate', readonly=True)
    name = fields.Char(string='Certificate No.', readonly=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Pending'),
        ('approved', 'Approved'),
        ('cancelled', 'Cancelled'),
    ], string='Status', readonly=True)
    active = fields.Boolean(readonly=True)
    transport_type = fields.Selection([
        ('sea', 'Sea'),
        ('road', 'Road'),
        ('pallet', 'Wooden Pallet'),
        ('air', 'Air'),
    ], string='Transport Type', readonly=True)

    company_id = fields.Many2one('res.company', string='Company', readonly=True)
    branch_id = fields.Many2one('res.branch', string='Branch', readonly=True)
    province_id = fields.Many2one('res.country.state', string='Province/City', readonly=True)
    customer_id = fields.Many2one('res.partner', string='Customer', readonly=True)
    shipper_id = fields.Many2one('res.partner', string='Shipper', readonly=True)
    consignee_id = fields.Many2one('res.partner', string='Consignee', readonly=True)
    user_id = fields.Many2one('res.users', string='Created by', readonly=True)

    fumigation_date = fields.Date(string='Fumigation Date', readonly=True)
    defumigation_date = fields.Date(string='Defumigation Date', readonly=True)
    shipment_date = fields.Date(string='Shipment Date', readonly=True)
    issued_date = fields.Date(string='Issued Date', readonly=True)
    create_date = fields.Datetime(string='Created on', readonly=True)

    bl_number = fields.Char(string='Bill of Lading', readonly=True)
    vessel_name = fields.Char(string='Mean of Conveyance', readonly=True)
    port_loading_id = fields.Many2one('freight.catalog.port', string='Port of Loading', readonly=True)
    port_discharge_id = fields.Many2one('freight.catalog.port', string='Port of Discharge', readonly=True)
    delivery_place = fields.Char(string='Place of Delivery', readonly=True)
    cargo_name = fields.Char(string='Commodity', readonly=True)
    quantity = fields.Char(string='Quantity', readonly=True)
    gross_weight = fields.Char(string='Weight', readonly=True)
    chemical_id = fields.Many2one('seenpo.fumigation.catalog.chemical', string='Chemical', readonly=True)
    fumigation_place = fields.Char(string='Fumigation Place', readonly=True)

    # ------------------------------------------------------------------
    # Container information
    # ------------------------------------------------------------------
    container_line_id = fields.Many2one('seenpo.fumigation.certificate.container',
                                        string='Container Line', readonly=True)
    sequence = fields.Integer(readonly=True)
    container_no = fields.Char(string='Container No.', readonly=True)
    seal_no = fields.Char(string='Seal No.', readonly=True)
    all_container_nos = fields.Char(string='All Containers of Certificate', readonly=True,
                                    help="Every container number of the certificate, comma separated.")

    # ------------------------------------------------------------------
    # Measures
    # ------------------------------------------------------------------
    certificate_count = fields.Float(string='# Certificates', readonly=True, digits=(16, 2),
                                     group_operator='sum')
    container_count = fields.Integer(string='# Containers', readonly=True, group_operator='sum')
    dosage_number = fields.Float(string='Dosage (avg)', readonly=True, group_operator='avg')
    exposure_time_hour = fields.Float(string='Exposure Time (avg)', readonly=True, group_operator='avg')

    # ------------------------------------------------------------------
    # SQL
    # ------------------------------------------------------------------
    def _select(self):
        return """
            SELECT
                -- unique, stable id: even = container line, odd = certificate without line
                CASE WHEN ln.id IS NOT NULL THEN ln.id * 2 ELSE cert.id * 2 + 1 END AS id,
                cert.id                     AS certificate_id,
                cert.name                   AS name,
                cert.state                  AS state,
                cert.active                 AS active,
                cert.transport_type         AS transport_type,
                cert.company_id             AS company_id,
                cert.branch_id              AS branch_id,
                cert.province_id            AS province_id,
                cert.customer_id            AS customer_id,
                cert.shipper_id             AS shipper_id,
                cert.consignee_id           AS consignee_id,
                cert.create_uid             AS user_id,
                cert.fumigation_date        AS fumigation_date,
                cert.defumigation_date      AS defumigation_date,
                cert.shipment_date          AS shipment_date,
                cert.issued_date            AS issued_date,
                cert.create_date            AS create_date,
                cert.bl_number              AS bl_number,
                cert.vessel_name            AS vessel_name,
                cert.port_loading_id        AS port_loading_id,
                cert.port_discharge_id      AS port_discharge_id,
                cert.delivery_place         AS delivery_place,
                LEFT(cert.cargo_name, 200)  AS cargo_name,
                cert.quantity               AS quantity,
                cert.gross_weight           AS gross_weight,
                cert.chemical_id            AS chemical_id,
                cert.fumigation_place       AS fumigation_place,
                ln.id                       AS container_line_id,
                COALESCE(ln.sequence, 0)    AS sequence,
                CASE
                    WHEN ln.id IS NOT NULL THEN NULLIF(TRIM(ln.container_no), '')
                    ELSE NULLIF(TRIM(cert.container_no), '')
                END                         AS container_no,
                NULLIF(TRIM(ln.seal_no), '') AS seal_no,
                COALESCE(agg.all_container_nos, NULLIF(TRIM(cert.container_no), '')) AS all_container_nos,
                1.0 / GREATEST(COALESCE(agg.line_count, 0), 1) AS certificate_count,
                CASE
                    WHEN ln.id IS NOT NULL AND NULLIF(TRIM(ln.container_no), '') IS NOT NULL THEN 1
                    -- legacy certificates: container typed in the old free-text field
                    WHEN ln.id IS NULL AND NULLIF(TRIM(cert.container_no), '') IS NOT NULL THEN 1
                    ELSE 0
                END                         AS container_count,
                cert.dosage_number          AS dosage_number,
                cert.exposure_time_hour     AS exposure_time_hour
        """

    def _from(self):
        return """
            FROM seenpo_fumigation_certificate cert
            LEFT JOIN seenpo_fumigation_certificate_container ln
                   ON ln.certificate_id = cert.id
            LEFT JOIN (
                SELECT
                    c.certificate_id,
                    COUNT(*) AS line_count,
                    STRING_AGG(NULLIF(TRIM(c.container_no), ''), ', ' ORDER BY c.sequence, c.id)
                        AS all_container_nos
                FROM seenpo_fumigation_certificate_container c
                GROUP BY c.certificate_id
            ) agg ON agg.certificate_id = cert.id
        """

    def _query(self):
        return '%s %s' % (self._select(), self._from())

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute('CREATE OR REPLACE VIEW %s AS (%s)' % (self._table, self._query()))

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_open_certificate(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'seenpo.fumigation.certificate',
            'res_id': self.certificate_id.id,
            'view_mode': 'form',
            'target': 'current',
        }
