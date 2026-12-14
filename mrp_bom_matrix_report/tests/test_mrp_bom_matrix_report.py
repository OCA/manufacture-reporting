# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestMrpBomMatrixReport(BaseCommon):
    _test_user_groups = ("mrp.group_mrp_user",)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Report = cls.env["mrp.bom.matrix.report"]
        cls.category = cls.env["product.category"].create({"name": "Matrix"})
        cls.top_1 = cls._create_product("Top 1", categ_id=cls.category.id)
        cls.top_2 = cls._create_product("Top 2")
        cls.sub = cls._create_product("Subassembly")
        cls.component = cls._create_product("Component")
        cls.shared = cls._create_product("Shared Component")
        cls._create_bom(cls.top_1, cls.sub + cls.shared)
        cls._create_bom(cls.top_2, cls.sub)
        cls._create_bom(cls.sub, cls.component)
        cls.env.flush_all()

    @classmethod
    def _create_product(cls, name, **kwargs):
        return cls.env["product.product"].create(
            {"name": name, "is_storable": True, **kwargs}
        )

    @classmethod
    def _create_bom(cls, product, components, **kwargs):
        return cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": product.product_tmpl_id.id,
                "bom_line_ids": [
                    (0, 0, {"product_id": component.id, "product_qty": 1})
                    for component in components
                ],
                **kwargs,
            }
        )

    def _get_usage(self, component):
        lines = self.Report.search([("component_id", "=", component.id)])
        return {line.parent_template_id: line.count_parent_usage for line in lines}

    def test_01_one_line_per_component_and_parent(self):
        self.assertEqual(
            self._get_usage(self.sub),
            {self.top_1.product_tmpl_id: 1, self.top_2.product_tmpl_id: 1},
        )
        self.assertEqual(self._get_usage(self.shared), {self.top_1.product_tmpl_id: 1})

    def test_02_usage_counts_top_level_parents(self):
        """A component of a subassembly counts the finished products that
        the subassembly ends up in."""
        self.assertEqual(self._get_usage(self.component), {self.sub.product_tmpl_id: 2})

    def test_03_parent_category(self):
        line = self.Report.search(
            [
                ("component_id", "=", self.shared.id),
                ("parent_template_id", "=", self.top_1.product_tmpl_id.id),
            ]
        )
        self.assertEqual(line.parent_category_id, self.category)

    def test_04_group_by_component(self):
        groups = self.Report.formatted_read_group(
            [("component_id", "in", (self.sub + self.component).ids)],
            ["component_id"],
            ["count_parent_usage:sum", "__count"],
        )
        usage = {
            group["component_id"][0]: (
                group["count_parent_usage:sum"],
                group["__count"],
            )
            for group in groups
        }
        self.assertEqual(usage, {self.sub.id: (2, 2), self.component.id: (2, 1)})

    def test_05_report_is_read_only(self):
        line = self.Report.search([("component_id", "=", self.component.id)])
        with self.assertRaises(AccessError):
            line.write({"count_parent_usage": 5})

    def test_06_views_load(self):
        for view_type in ("list", "form", "pivot", "search"):
            self.Report.get_view(view_type=view_type)
