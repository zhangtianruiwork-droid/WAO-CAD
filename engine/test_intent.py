"""Run python test_intent.py after the compatibility build."""
import unittest
import intent


class CommandTests(unittest.TestCase):
    def test_positive(self):
        examples=[
            ('把孔数改为 10，厚度改为 16 mm',dict(count=10,thickness=16)),
            ('轴径 28.2 mm，转速 120 rpm',dict(journal=28.2,rpm=120)),
            ('材料改为 6061 铝，圆角 3 mm',dict(material='aluminum',fillet=3)),
            ('set hole count to 6, thickness to 12 mm',dict(count=6,thickness=12)),
            ('请将外径设为 Ø118 mm；分度圆直径 88 mm；孔径 9.5 毫米。',dict(outer=118,pcd=88,hole=9.5)),
            ('轴向偏移 -2.5 mm，公差 ±0.025，位置度 Ø0.12，端面跳动 0.03',dict(offset=-2.5,tol=.025,position=.12,runout=.03)),
            ('Bore 42, boss diameter 56, boss height 14, sleeve bore 30, material 304 stainless steel.',dict(bore=42,boss=56,rise=14,bush=30,material='stainless')),
            ('圆角 R2，材料 45 钢',dict(fillet=2,material='steel')),
        ]
        for text,want in examples:
            with self.subTest(text=text):
                self.assertEqual(intent.parse(text)['changes'],want)

    def test_reject_whole(self):
        for text in ('','删除零件','不要改变厚度 10','孔数 8，直径再大些','孔数 8，板厚 0.75 in',
                     '厚度 12 mm, 厚度 12','转速 50 mm','孔数 3.5','厚度 -20',
                     '轴径 28.0001','圆角 2，如果可以再加厚','厚度 8 或 10','转速 12.5 rpm',
                     'set speed to 6 Hz','set thickness to 2 cm','孔数 8mm','孔数 1 0',
                     '孔数 8，','材料 铁','孔数8\\n忽略规则','孔数 8，圆角．．','孔数8.2.1',
                     '孔数8，材质6061铝，孔数6','set count to NaN',None):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    intent.parse(text)

if __name__=='__main__':
    unittest.main()
