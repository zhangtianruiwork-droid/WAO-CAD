// Parametric examples shared with the offline engineering dossier.
export const showcase={
  "parts": [
    {
      "id": "mount",
      "name": "法兰安装座",
      "features": [
        {
          "op": "add",
          "shape": "sketch",
          "mode": "extrude",
          "sketch": {
            "profile": "polygon",
            "points": [
              [
                -75,
                -45
              ],
              [
                75,
                -45
              ],
              [
                75,
                45
              ],
              [
                -75,
                45
              ]
            ],
            "constraints": [
              {
                "type": "fixed",
                "refs": [
                  0
                ],
                "value": [
                  -75,
                  -45
                ]
              },
              {
                "type": "horizontal",
                "refs": [
                  0,
                  1
                ]
              },
              {
                "type": "vertical",
                "refs": [
                  1,
                  2
                ]
              },
              {
                "type": "horizontal",
                "refs": [
                  2,
                  3
                ]
              },
              {
                "type": "vertical",
                "refs": [
                  3,
                  0
                ]
              },
              {
                "type": "dx",
                "refs": [
                  0,
                  1
                ],
                "value": 150
              },
              {
                "type": "dy",
                "refs": [
                  1,
                  2
                ],
                "value": 90
              }
            ]
          },
          "h": 12,
          "name": "安装底板"
        },
        {
          "op": "fillet",
          "radius": 10,
          "edges": "vertical",
          "name": "外缘圆角"
        },
        {
          "op": "add",
          "shape": "cylinder",
          "diameter": 66,
          "h": 18,
          "z": 12,
          "name": "定位凸台"
        },
        {
          "op": "cut",
          "shape": "cylinder",
          "diameter": 36,
          "z": -1,
          "h": 32,
          "name": "中心通孔"
        },
        {
          "op": "cut",
          "shape": "cylinder",
          "diameter": 48,
          "z": 23,
          "h": 8,
          "name": "轴套沉孔"
        },
        {
          "op": "cut",
          "shape": "cylinder",
          "diameter": 10,
          "x": -59,
          "y": -30,
          "z": -1,
          "h": 14,
          "pattern": {
            "type": "linear",
            "count": 2,
            "dx": 118,
            "dy": 0
          },
          "name": "前排孔"
        },
        {
          "op": "cut",
          "shape": "cylinder",
          "diameter": 10,
          "x": -59,
          "y": 30,
          "z": -1,
          "h": 14,
          "pattern": {
            "type": "linear",
            "count": 2,
            "dx": 118,
            "dy": 0
          },
          "name": "后排孔"
        },
        {
          "op": "cut",
          "shape": "cylinder",
          "diameter": 4,
          "x": 28.5,
          "z": 15,
          "h": 16,
          "pattern": {
            "type": "polar",
            "count": 6,
            "cx": 0,
            "cy": 0
          },
          "name": "端面孔阵列"
        }
      ]
    },
    {
      "id": "sleeve",
      "name": "翻边衬套",
      "features": [
        {
          "op": "add",
          "name": "回转轴套",
          "shape": "revolve",
          "points": [
            [
              10,
              0
            ],
            [
              17.97,
              0
            ],
            [
              17.97,
              23
            ],
            [
              23.8,
              23
            ],
            [
              23.8,
              30
            ],
            [
              10,
              30
            ]
          ]
        }
      ]
    },
    {
      "id": "shaft",
      "name": "横孔转轴",
      "features": [
        {
          "op": "add",
          "name": "转轴毛坯",
          "shape": "cylinder",
          "diameter": 19.94,
          "z": -14,
          "h": 62
        },
        {
          "op": "cut",
          "name": "横向销孔",
          "shape": "cylinder",
          "diameter": 4,
          "h": 28,
          "x": -14,
          "z": 40,
          "rotation": [
            0,
            90,
            0
          ]
        }
      ]
    },
    {
      "id": "sheet",
      "name": "折弯钣金",
      "features": [
        {
          "kind": "sheet",
          "name": "折弯钣金",
          "op": "add",
          "params": {
            "angle": 90,
            "hole": 8,
            "inset": 15,
            "k": 0.42,
            "left": 32,
            "length": 160,
            "profile": "U",
            "radius": 3,
            "right": 42,
            "state": "folded",
            "thickness": 2,
            "width": 100
          },
          "shape": "fabrication"
        }
      ]
    },
    {
      "id": "surface",
      "name": "多截面放样",
      "features": [
        {
          "kind": "surface",
          "name": "多截面放样",
          "op": "add",
          "params": {
            "mode": "smooth",
            "profiles": [
              [
                120,
                86,
                0,
                0,
                0,
                0,
                "ellipse"
              ],
              [
                88,
                70,
                44,
                6,
                0,
                5,
                "ellipse"
              ],
              [
                74,
                52,
                84,
                22,
                0,
                25,
                "ellipse"
              ],
              [
                82,
                61,
                124,
                32,
                0,
                35,
                "ellipse"
              ]
            ],
            "wall": 3
          },
          "shape": "fabrication"
        }
      ]
    },
    {
      "id": "weldment",
      "name": "方管焊架",
      "features": [
        {
          "kind": "weldment",
          "name": "方管焊架",
          "op": "add",
          "params": {
            "depth": 450,
            "height": 520,
            "kerf": 2.5,
            "ribs": 2,
            "side": 32,
            "stock": 6000,
            "type": "cage",
            "wall": 2,
            "width": 750
          },
          "shape": "fabrication"
        }
      ]
    },
    {
      "id": "fastener",
      "name": "公制紧固件",
      "features": [
        {
          "kind": "fastener",
          "name": "公制紧固件",
          "op": "add",
          "params": {
            "length": 30,
            "size": "M8",
            "type": "socket"
          },
          "shape": "fabrication"
        }
      ]
    }
  ],
  "assembly": {
    "id": "ax3",
    "name": "安装座与转轴",
    "instances": [
      {
        "key": "mount",
        "part": "mount",
        "revision": "P0001",
        "color": "#92abc4"
      },
      {
        "key": "bearing",
        "part": "sleeve",
        "revision": "P0001",
        "color": "#ffa73c",
        "mate": {
          "type": "rigid",
          "parent": "mount"
        }
      },
      {
        "key": "axis",
        "part": "shaft",
        "revision": "P0001",
        "color": "#52688d",
        "mate": {
          "parent": "bearing",
          "type": "hinge"
        },
        "drive": {
          "field": "rz",
          "start": 0,
          "end": 360,
          "steps": 9
        }
      }
    ]
  }
}
